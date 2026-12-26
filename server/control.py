"""Control the running server over a line-JSON Unix domain socket.

POSIX-only. The socket lives at ``<config_dir>/control.sock`` and accepts one
JSON object per line: ``{"cmd":"status"}``, ``{"cmd":"stop"}`` and
``{"cmd":"tunnel","action":"on"|"off"}``. Responses are
``{"ok":true, ...}`` or ``{"ok":false,"error":"..."}``.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Callable

CONTROL_SOCKET_NAME = "control.sock"

logger = logging.getLogger("pchw.control")


class NotSupportedError(RuntimeError):
    """Control subcommands are not available on this platform."""


def _socket_path(config_dir: Path) -> Path:
    return Path(config_dir) / CONTROL_SOCKET_NAME


async def _handle_client(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    *,
    status: Callable[[], dict],
    stop: Callable[[], None],
    tunnel_action: Callable[[str], bool],
) -> None:
    """Serve one connection: read one JSON request, write one JSON response."""

    def respond(payload: dict) -> None:
        writer.write((json.dumps(payload) + "\n").encode("utf-8"))

    try:
        raw = await asyncio.wait_for(reader.readline(), timeout=10.0)
    except (asyncio.TimeoutError, asyncio.IncompleteReadError):
        writer.close()
        return
    if not raw:
        writer.close()
        return

    try:
        request = json.loads(raw.decode("utf-8").strip())
    except (ValueError, UnicodeDecodeError):
        respond({"ok": False, "error": "invalid JSON"})
        await writer.drain()
        writer.close()
        return

    cmd = request.get("cmd") if isinstance(request, dict) else None

    if cmd == "stop":
        # Respond first so the client receives {"ok":true} before the server
        # begins shutting down; otherwise the client times out.
        respond({"ok": True})
        await writer.drain()
        writer.close()
        stop()
        return

    try:
        if cmd == "status":
            response = {"ok": True, **status()}
        elif cmd == "tunnel":
            action = request.get("action") if isinstance(request, dict) else None
            response = {"ok": bool(tunnel_action(action))}
        else:
            response = {"ok": False, "error": "unknown command"}
    except Exception as exc:  # action failures are reported, not fatal
        logger.exception("control command %r failed", cmd)
        response = {"ok": False, "error": str(exc)}

    respond(response)
    await writer.drain()
    writer.close()


async def start_control_server(
    config_dir: Path,
    *,
    status: Callable[[], dict],
    stop: Callable[[], None],
    tunnel_action: Callable[[str], bool],
) -> None:
    """Serve the control protocol on ``<config_dir>/control.sock`` forever.

    A stale socket file left by a crashed process is unlinked before bind
    (Review Focus #3). If bind still raises ``OSError`` (a live listener or
    ``AddressInUse``/``FileExistsError``), the path is unlinked once and the
    bind is retried.
    """
    config_dir = Path(config_dir)
    socket_path = _socket_path(config_dir)

    async def _client(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        await _handle_client(reader, writer, status=status, stop=stop, tunnel_action=tunnel_action)

    server = None
    for attempt in (1, 2):
        try:
            if socket_path.exists():
                socket_path.unlink()
            server = await asyncio.start_unix_server(_client, path=str(socket_path))
            break
        except OSError:
            if attempt == 2:
                raise
            try:
                socket_path.unlink()
            except OSError:
                pass
    async with server:
        await server.serve_forever()


def send_command(config_dir: Path, payload: dict, timeout: float = 3.0) -> dict:
    """Send one JSON request to the control socket and return the decoded response.

    POSIX only; raises :class:`NotSupportedError` on Windows.
    """
    if sys.platform == "win32":
        raise NotSupportedError(
            "control subcommands are not available on Windows; use the tray"
        )

    async def _send() -> dict:
        reader, writer = await asyncio.wait_for(
            asyncio.open_unix_connection(str(_socket_path(config_dir))), timeout=timeout
        )
        writer.write((json.dumps(payload) + "\n").encode("utf-8"))
        await writer.drain()
        line = await asyncio.wait_for(reader.readline(), timeout=timeout)
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        return json.loads(line.decode("utf-8").strip())

    return asyncio.run(_send())
