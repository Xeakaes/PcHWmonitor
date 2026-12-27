import argparse
import asyncio
import logging
import os
import secrets
import signal
import sys
import threading
from pathlib import Path
from typing import Callable

from app import _run_forever, build_app
from control import NotSupportedError, send_command, start_control_server
from tray import _run_with_tray, connection_payload, try_run_tray
from tunnel import TunnelManager, default_config_dir

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("pchw.cli")

import qrcode


def print_startup_banner(token: str, scheme: str, ssl_enabled: bool, tunnel_url: str | None, port: int) -> None:
    """Print terminal connection details, plus an ASCII QR when qrcode can render it."""
    print(f"\n{'='*50}")
    try:
        qr = qrcode.QRCode(box_size=1, border=2)
        qr.add_data(connection_payload(port, token, tunnel_url))
        qr.make(fit=True)
        qr.print_ascii(tty=False)
    except Exception as exc:
        logger.warning("ASCII QR could not be rendered: %s", exc)
    print("  Scan with the app (Fill via QR)")
    print(f"  ACCESS TOKEN: {token}")
    print("  Enter this in the Android app's Access Key field")
    if ssl_enabled:
        print(f"  SSL: enabled ({scheme}://)")
    print(f"{'='*50}\n")


def _redirect_noconsole_streams() -> None:
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    if getattr(sys, "frozen", False):
        try:
            handler = logging.FileHandler(Path(sys.executable).parent / "pchw.log", encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
            logging.getLogger().addHandler(handler)
        except Exception:
            pass


def load_or_create_token(config_dir: Path) -> str:
    """Return the persisted access token, creating one (mode 0600) if missing.

    Reads ``<config_dir>/token`` if present and non-empty, otherwise generates
    ``secrets.token_urlsafe(32)`` and writes it with mode 0600 so the token
    survives restarts without being readable by other users.
    """
    config_dir = Path(config_dir)
    config_dir.mkdir(parents=True, exist_ok=True)
    token_path = config_dir / "token"
    if token_path.exists():
        token = token_path.read_text(encoding="utf-8").strip()
        if token:
            return token
    token = secrets.token_urlsafe(32)
    fd = os.open(token_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(token)
    return token


def _build_control_factory(
    config_dir: Path,
    status: Callable[[], dict],
    stop: Callable[[], None],
    tunnel_action: Callable[[str], bool],
):
    """Build the control-socket server starter, or None on Windows.

    The control socket is POSIX-only; on win32 the subcommands print
    "use the tray" and the server must never start a Unix socket.
    """
    if sys.platform == "win32":
        return None
    return lambda: start_control_server(
        config_dir, status=status, stop=stop, tunnel_action=tunnel_action
    )


def _run_client(argv: list[str]) -> None:
    """Talk to a running server over the control socket: stop | status | tunnel on|off."""
    config_dir = default_config_dir()
    subcommand = argv[0]

    try:
        if subcommand == "status":
            resp = send_command(config_dir, {"cmd": "status"})
            if resp.get("ok"):
                print(f"source={resp.get('source')} port={resp.get('port')} tunnel={resp.get('tunnel')}")
            else:
                print(f"status: {resp.get('error') or 'failed'}", file=sys.stderr)
                sys.exit(1)

        elif subcommand == "stop":
            resp = send_command(config_dir, {"cmd": "stop"})
            if not resp.get("ok"):
                print(f"stop: {resp.get('error') or 'failed'}", file=sys.stderr)
                sys.exit(1)

        elif subcommand == "tunnel":
            if len(argv) < 2 or argv[1] not in {"on", "off"}:
                print("usage: main.py tunnel on|off", file=sys.stderr)
                sys.exit(2)
            resp = send_command(config_dir, {"cmd": "tunnel", "action": argv[1]})
            if resp.get("ok"):
                print(f"tunnel {argv[1]}: ok")
            else:
                print(f"tunnel {argv[1]}: {resp.get('error') or 'failed'}", file=sys.stderr)
                sys.exit(1)

        else:  # unreachable: guarded by the caller
            print(f"unknown subcommand: {subcommand}", file=sys.stderr)
            sys.exit(2)

    except NotSupportedError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
    except OSError as exc:
        print(f"could not reach the control server: {exc}", file=sys.stderr)
        sys.exit(1)


def main() -> None:
    _redirect_noconsole_streams()

    argv = sys.argv[1:]
    if argv and argv[0] in {"stop", "status", "tunnel"}:
        _run_client(argv)
        return
    if argv and argv[0] == "start":
        # explicit `start` means "run": strip it so the parser sees the flags.
        sys.argv = [sys.argv[0]] + argv[1:]

    parser = argparse.ArgumentParser(description="PC HW Monitor bridge server")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--simulate", action="store_true", help="generate fake data instead of reading hardware")
    parser.add_argument("--source", choices=["auto", "http", "lib", "linux"], default="auto", help="data source: auto | http (LibreHardwareMonitor remote web server) | lib (embedded LibreHardwareMonitorLib) | linux (native sysfs/psutil source on POSIX)")
    parser.add_argument("--lhm-url", default="http://127.0.0.1:8085/data.json")
    parser.add_argument("--interval", type=int, default=1000, help="broadcast interval in ms")
    parser.add_argument("--fps-process", default=None, help="process name to measure FPS for (empty = auto)")
    parser.add_argument("--token", default=None, help="require clients to authenticate with this token")
    parser.add_argument("--ssl-cert", default=None, help="path to PEM certificate file for WSS, or 'auto' for self-signed")
    parser.add_argument("--ssl-key", default=None, help="path to PEM private key file for WSS")
    parser.add_argument("--tunnel", default=None, nargs="?", const="quick",
                        help="start a Cloudflare Tunnel. Use 'quick' for temporary URL, or provide a tunnel name for persistent URL")
    parser.add_argument("--tunnel-hostname", default=None, help="public hostname for a named tunnel (falls back to saved tunnel config)")
    args = parser.parse_args()

    # Always require auth: reuse persisted token, auto-generate if missing.
    # An explicit --token always wins and is never written to disk.
    token = args.token if args.token else load_or_create_token(default_config_dir())

    # SSL setup
    ssl_cert = args.ssl_cert
    ssl_key = args.ssl_key
    if ssl_cert == "auto":
        from certs import load_or_create_cert
        import platform
        import socket
        hostname = platform.node()
        # Resolve local IP for SAN
        try:
            local_ip = socket.gethostbyname(hostname)
        except Exception:
            local_ip = "127.0.0.1"
        # Persist a self-signed cert (pin is stable across restarts)
        ssl_cert, ssl_key, _ = load_or_create_cert(default_config_dir(), hostname, local_ip)

    app = build_app(simulate=args.simulate, lhm_url=args.lhm_url, interval_ms=args.interval, source=args.source, fps_process=args.fps_process, token=token)
    if args.simulate:
        logger.info("running in SIMULATION mode on 0.0.0.0:%d", args.port)
    else:
        logger.info("running with source=%s on 0.0.0.0:%d (auth required)", args.source, args.port)

    # Cloudflare Tunnel — one shared manager (also handed to the tray)
    manager = TunnelManager(
        on_state=lambda s: logger.info("tunnel state: %s", s.value),
        on_url=lambda u: print(f"  TUNNEL: {u}"),
    )
    tls = bool(ssl_cert)
    if args.tunnel == "quick":
        ok = manager.start_quick(args.port, tls=tls)
    elif args.tunnel is not None:
        hostname = args.tunnel_hostname or manager.get_config().hostname
        if not hostname:
            logger.error("named tunnel needs a hostname (--tunnel-hostname or saved config)")
            sys.exit(1)
        ok = manager.start_named(args.tunnel, hostname, args.port, tls=tls)
    else:
        ok = True
    if not ok:
        logger.error("tunnel failed: %s", manager.last_error)
        sys.exit(1)

    # uvicorn installs its own SIGTERM handler inside serve(), so install ours
    # first: a SIGTERM before/outside uvicorn's handler becomes SystemExit(0)
    # so the finally block below always runs and stops the tunnel.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    config_dir = default_config_dir()
    stop_event = threading.Event()

    def status() -> dict:
        return {
            "port": args.port,
            "tunnel": manager.state.value,
            "source": app.state.welcome.source,
        }

    def stop() -> None:
        # Existing graceful shutdown path: uvicorn should_exit via stop_event.
        # The control socket handler calls this only after it has sent the
        # {"ok": true} response, so the client never times out.
        stop_event.set()

    def tunnel_action(action: str) -> bool:
        # Reuse the existing TunnelManager; no new tunnel logic.
        if action == "on":
            return manager.start_quick(args.port, tls=tls)
        if action == "off":
            manager.stop()
            return True
        return False

    control_factory = _build_control_factory(config_dir, status, stop, tunnel_action)

    try:
        use_tray = getattr(sys, "frozen", False) and not args.simulate
        tray_error = None
        if use_tray:
            if not try_run_tray():
                tray_error = "no tray backend available"
            else:
                try:
                    _run_with_tray(
                        app,
                        args.port,
                        ssl_cert=ssl_cert,
                        ssl_key=ssl_key,
                        tunnel_manager=manager,
                        stop_event=stop_event,
                        control_factory=control_factory,
                    )
                except Exception as exc:
                    # Tray backend present but blew up at runtime (e.g. no
                    # display server): fall back to headless instead of
                    # crashing the frozen executable.
                    tray_error = exc
        if tray_error is not None:
            logger.warning("tray unavailable (%s); running headless", tray_error)
            use_tray = False

        if not use_tray:
            scheme = "wss" if ssl_cert else "ws"
            print_startup_banner(
                token,
                scheme,
                bool(ssl_cert),
                manager.url,
                args.port,
            )
            if manager.url:
                print(f"  TUNNEL: {manager.url}")
            elif args.tunnel is not None:
                print(f"  TUNNEL: starting... check tray icon or logs")
            print(f"{'='*50}\n")
            asyncio.run(
                _run_forever(
                    app,
                    args.port,
                    stop_event=stop_event,
                    ssl_cert=ssl_cert,
                    ssl_key=ssl_key,
                    control_factory=control_factory,
                )
            )
    finally:
        manager.stop()


if __name__ == "__main__":
    main()