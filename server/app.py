import asyncio
import atexit
import hmac
import json
import logging
import platform
import sys
import threading
import time
from pathlib import Path
from typing import Awaitable, Callable

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from adapters.fps import PresentMonFps
from adapters.lhm import LhmAdapter
from adapters.lhm_lib import LhmLibAdapter
from adapters.linux_source import LinuxSource
from adapters.simulator import Simulator
from adapters.system import SystemAdapter
from discovery import start_broadcast, stop_broadcast
from hub import Hub
from schema import StatusMessage, WelcomeMessage

logger = logging.getLogger("pchw.app")


def _unavailable_sample() -> StatusMessage:
    return StatusMessage(timestamp=int(time.time()), available=False, error="LibreHardwareMonitorLib.dll not found")


def _lib_available() -> LhmLibAdapter | None:
    try:
        adapter = LhmLibAdapter()
        return adapter
    except Exception:
        return None


def _presentmon_path() -> str:
    if getattr(sys, "frozen", False):
        base = Path(sys._MEIPASS)
    else:
        base = Path(__file__).resolve().parent
    candidate = base / "PresentMon64.exe"
    if not candidate.exists():
        candidate = base / "presentmon" / "PresentMon64.exe"
    return str(candidate)


# Rate limiting: {ip: [timestamp, ...]} — max 10 connections per 60s.
# Attempts are reserved before authentication and refunded on success so
# legitimate clients are never locked out (BULGU-12).
_MAX_CONNS_PER_MIN = 10
_RATE_WINDOW = 60.0
_conn_attempts: dict[str, list[float]] = {}


def _reserve_attempt(ip: str) -> float | None:
    """Reserve a connection attempt before authentication.

    Prunes expired stamps, rejects once the per-IP cap is reached, and
    records a new stamp. Returns the stamp on success or None when the
    rate limit has been reached.
    """
    now = time.monotonic()
    cutoff = now - _RATE_WINDOW
    for known in list(_conn_attempts):
        _conn_attempts[known] = [t for t in _conn_attempts[known] if t > cutoff]
        if not _conn_attempts[known]:
            del _conn_attempts[known]
    if len(_conn_attempts.get(ip, ())) >= _MAX_CONNS_PER_MIN:
        return None
    _conn_attempts.setdefault(ip, []).append(now)
    return now


def _refund_attempt(ip: str, stamp: float) -> None:
    """Refund a reserved attempt, e.g. after successful authentication."""
    recent = _conn_attempts.get(ip, [])
    if stamp in recent:
        recent.remove(stamp)


def build_app(
    *,
    simulate: bool = False,
    lhm_url: str = "http://127.0.0.1:8085/data.json",
    interval_ms: int = 1000,
    source: str = "auto",
    fps_process: str | None = None,
    token: str | None = None,
    auth_timeout: float = 5.0,
) -> FastAPI:
    if simulate:
        sim = Simulator()
        sample = sim.sample
        source_name = "simulator"
        pc_name = platform.node() or "SIM-PC"
    else:
        chosen = source
        adapter = None
        if chosen == "auto" and sys.platform != "win32":
            # POSIX auto: native Linux source; never imports/constructs clr/LHM
            # (Focus #5). The BULGU-39 single-init block below is win32-only now.
            chosen = "linux"
        if chosen == "auto":
            # Resolve the adapter once: reuse it for the lib branch instead of
            # constructing LhmLibAdapter a second time (BULGU-39).
            adapter = _lib_available()
            chosen = "lib" if adapter is not None else "http"
        if chosen == "lib":
            if adapter is None:
                adapter = _lib_available()
            if adapter is not None:
                sample = adapter.fetch
                source_name = "lhm-lib"
            else:
                sample = _unavailable_sample
                source_name = "lhm-lib"
                logger.warning("lhm-lib init failed; reporting unavailable")
        elif chosen == "linux":
            sample = LinuxSource().fetch
            source_name = "linux"
        else:
            adapter = LhmAdapter(lhm_url=lhm_url)
            sample = adapter.fetch
            source_name = "librehardwaremonitor"
        pc_name = platform.node()

    if simulate:
        system_adapter = None
        fps_adapter = None
        base_sample = sample
    else:
        system_adapter = SystemAdapter(interval=interval_ms / 1000.0)
        exe_path = _presentmon_path()
        fps_adapter = PresentMonFps(exe_path=exe_path, process_name=fps_process or None)
        if not fps_adapter.start():
            fps_adapter = None
            logger.warning("PresentMon unavailable; FPS disabled")
        else:
            # Safety net: if the process crashes or is killed outright, the
            # PresentMon child (and its ETW session) must not outlive us.
            atexit.register(fps_adapter.stop)
        base_sample = sample

    def composite() -> StatusMessage:
        message = base_sample()
        if system_adapter is not None:
            disk, net = system_adapter.sample()
            message.disk = disk if message.disk is None else message.disk
            message.net = net if message.net is None else message.net
        if fps_adapter is not None:
            message.fps = fps_adapter.sample()
        return message

    hub = Hub(sample=composite, interval_ms=interval_ms)
    app = FastAPI(title="PC HW Monitor bridge", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.hub = hub
    app.state.fps_process = fps_process
    app.state.fps_adapter = fps_adapter
    app.state.fps_active = fps_adapter is not None
    app.state.welcome = WelcomeMessage(intervalMs=interval_ms, serverName=pc_name, source=source_name, pcName=pc_name)
    app.state.token = token
    app.state.auth_timeout = auth_timeout

    @app.get("/health")
    async def health():
        return {"ok": True}

    async def _authenticated(ws: WebSocket) -> bool:
        try:
            raw = await asyncio.wait_for(ws.receive_text(), timeout=app.state.auth_timeout)
        except (asyncio.TimeoutError, WebSocketDisconnect, KeyError):
            return False
        try:
            payload = json.loads(raw)
        except (json.JSONDecodeError, RecursionError, TypeError):
            return False
        if not isinstance(payload, dict) or payload.get("type") != "auth":
            return False
        supplied = payload.get("token")
        if not isinstance(supplied, str):
            return False
        # Compare UTF-8 bytes (surrogatepass) so non-ASCII / Turkish tokens work;
        # str compare_digest raises TypeError on non-ASCII.
        return hmac.compare_digest(
            supplied.encode("utf-8", "surrogatepass"),
            str(app.state.token).encode("utf-8", "surrogatepass"),
        )

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket):
        if ws.headers.get("origin"):
            # Browser-based clients always send an Origin header; the Android
            # app and CLI tools do not. Reject browser origins to block CSWSH.
            await ws.close(code=1008)
            return
        # Reserve the attempt before authenticating so the cap trips before
        # ws.accept(); the reservation is refunded on successful auth.
        client_ip = ws.client.host if ws.client else "unknown"
        # cloudflared connects from loopback, so without this every tunnel user
        # shares one bucket. LAN peers cannot use the header to dodge the limit.
        if client_ip in ("127.0.0.1", "::1"):
            client_ip = ws.headers.get("cf-connecting-ip") or client_ip
        stamp = _reserve_attempt(client_ip)
        if stamp is None:
            logger.warning("rate limit: rejected connection from %s", client_ip)
            await ws.close(code=1008)
            return
        await ws.accept()
        if app.state.token is not None and not await _authenticated(ws):
            logger.warning("client rejected: missing or invalid auth token")
            await ws.close(code=1008)
            return
        _refund_attempt(client_ip, stamp)
        await ws.send_text(app.state.welcome.model_dump_json())
        hub.register(ws)
        logger.info("client connected (%d total)", hub.client_count)
        try:
            while True:
                try:
                    await ws.receive_text()
                except Exception:
                    break
        except WebSocketDisconnect:
            pass
        finally:
            hub.unregister(ws)
            logger.info("client disconnected (%d total)", hub.client_count)

    return app


async def _run_forever(
    app: FastAPI,
    port: int,
    stop_event: threading.Event | None = None,
    ssl_cert: str | None = None,
    ssl_key: str | None = None,
    control_factory: Callable[[], Awaitable[None]] | None = None,
) -> None:
    task = asyncio.create_task(app.state.hub.tick_forever())
    # Start UDP broadcast for LAN discovery
    broadcast_thread = start_broadcast(port, app.state.welcome.serverName)
    monitor = None
    control_task = None
    try:
        config = uvicorn.Config(
            app, host="0.0.0.0", port=port,
            log_level="info", log_config=None, access_log=False,
            ssl_keyfile=ssl_key, ssl_certfile=ssl_cert,
        )
        server = uvicorn.Server(config)
        if stop_event is not None:
            monitor = asyncio.create_task(_wait_for_stop(server, stop_event))
        if control_factory is not None:
            control_task = asyncio.create_task(control_factory())
        await server.serve()
    finally:
        if control_task is not None:
            control_task.cancel()
        if monitor is not None:
            monitor.cancel()
        task.cancel()
        # Stop announcing a server that is about to disappear from the LAN.
        stop_broadcast(broadcast_thread)
        if app.state.fps_adapter is not None:
            app.state.fps_adapter.stop()


async def _wait_for_stop(server: uvicorn.Server, stop_event: threading.Event) -> None:
    while not stop_event.is_set():
        await asyncio.sleep(0.2)
    server.should_exit = True