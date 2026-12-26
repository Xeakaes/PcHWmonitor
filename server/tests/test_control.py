import asyncio
import stat
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cli  # noqa: E402

from control import (  # noqa: E402
    CONTROL_SOCKET_NAME,
    NotSupportedError,
    send_command,
    start_control_server,
)


def _start_server(config_dir, status, stop, tunnel_action):
    """Run start_control_server in a daemon thread; return once the socket answers."""

    def _run():
        asyncio.run(start_control_server(config_dir, status=status, stop=stop, tunnel_action=tunnel_action))

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    deadline = time.time() + 5.0
    socket_path = config_dir / CONTROL_SOCKET_NAME
    # exists() alone cannot be the readiness gate: a stale file pre-placed at the
    # path satisfies it immediately, before the server has unlinked/replaced it.
    # Wait for a real status round-trip so we only return once the live socket
    # is bound and answering.
    while not socket_path.exists():
        if time.time() > deadline:
            raise RuntimeError("control socket never appeared")
        time.sleep(0.01)
    while True:
        try:
            send_command(config_dir, {"cmd": "status"})
            break
        except Exception:
            if time.time() > deadline:
                raise RuntimeError("control socket never became ready")
            time.sleep(0.01)
    return thread


def test_status_roundtrip(tmp_path):
    seen = {"n": 0}

    def status():
        seen["n"] += 1
        return {"port": 9999, "tunnel": "off", "source": "linux"}

    stopped = []

    def stop():
        stopped.append(True)

    calls = []

    def tunnel_action(action):
        calls.append(action)
        return True

    _start_server(tmp_path, status, stop, tunnel_action)
    seen["n"] = 0

    resp = send_command(tmp_path, {"cmd": "status"})
    assert resp == {"ok": True, "port": 9999, "tunnel": "off", "source": "linux"}
    # The probe retries during _start_server may have run status() more than once;
    # reset so we count only this test's own request. Exactly one status() call.
    assert seen["n"] == 1
    assert stopped == []
    assert calls == []


def test_stop_invokes_stop_callback(tmp_path):
    stopped = []

    def stop():
        stopped.append(True)

    def status():
        return {"port": 8765, "tunnel": "off", "source": "linux"}

    def tunnel_action(action):
        return True

    _start_server(tmp_path, status, stop, tunnel_action)

    # The response must arrive before the server shuts down.
    resp = send_command(tmp_path, {"cmd": "stop"})
    assert resp == {"ok": True}
    assert stopped == [True]


def test_tunnel_action_forwards_on_off(tmp_path):
    calls = []

    def tunnel_action(action):
        calls.append(action)
        return True

    def status():
        return {"port": 8765, "tunnel": "off", "source": "linux"}

    def stop():
        pass

    _start_server(tmp_path, status, stop, tunnel_action)

    resp_on = send_command(tmp_path, {"cmd": "tunnel", "action": "on"})
    assert resp_on == {"ok": True}
    resp_off = send_command(tmp_path, {"cmd": "tunnel", "action": "off"})
    assert resp_off == {"ok": True}
    assert calls == ["on", "off"]


def test_stale_socket_file_is_unlinked_on_bind(tmp_path):
    # A garbage control.sock left by a crashed run must not block a new start.
    socket_path = tmp_path / CONTROL_SOCKET_NAME
    socket_path.write_text("garbage")

    def status():
        return {"port": 8765, "tunnel": "off", "source": "linux"}

    def stop():
        pass

    def tunnel_action(action):
        return True

    _start_server(tmp_path, status, stop, tunnel_action)
    # The garbage file must have been replaced by a real bound socket, not
    # merely still exist as the pre-placed regular file.
    assert stat.S_ISSOCK(socket_path.stat().st_mode)


def test_windows_client_raises_not_supported(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(
        NotSupportedError,
        match="control subcommands are not available on Windows; use the tray",
    ):
        send_command({}, {"cmd": "status"})


def test_control_factory_none_on_win32(monkeypatch, tmp_path):
    # The control socket server must NOT be built on Windows at all.
    monkeypatch.setattr(sys, "platform", "win32")
    factory = cli._build_control_factory(
        tmp_path, lambda: {}, lambda: None, lambda action: True
    )
    assert factory is None


def test_control_factory_callable_on_posix(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "linux")
    started = []

    def fake_start(config_dir, *, status, stop, tunnel_action):
        started.append(True)

    monkeypatch.setattr(cli, "start_control_server", fake_start)
    factory = cli._build_control_factory(
        tmp_path, lambda: {}, lambda: None, lambda action: True
    )
    assert callable(factory)
    factory()
    assert started == [True]
