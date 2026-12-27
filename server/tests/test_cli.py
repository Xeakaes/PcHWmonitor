import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cli import load_or_create_token  # noqa: E402


def test_print_startup_banner_contains_qr_and_connection_info(monkeypatch, capsys):
    import cli

    monkeypatch.setattr(cli, "connection_payload", lambda port, token, tunnel_url: "pchw://connect?ip=192.168.1.50&port=8765&token=secret")

    class _Qr:
        def add_data(self, payload):
            assert payload == "pchw://connect?ip=192.168.1.50&port=8765&token=secret"

        def make(self, fit=True):
            pass

        def print_ascii(self, tty=False, invert=False):
            assert tty is False
            print("ASCII-QR")

    monkeypatch.setattr(cli.qrcode, "QRCode", lambda **kwargs: _Qr())

    cli.print_startup_banner("secret", "ws", False, None, 8765)

    output = capsys.readouterr().out
    assert "ASCII-QR" in output
    assert "ACCESS TOKEN: secret" in output
    assert "Enter this in the Android app's Access Key field" in output


def test_qr_render_failure_keeps_server_banner(monkeypatch, capsys):
    import cli

    monkeypatch.setattr(cli, "connection_payload", lambda port, token, tunnel_url: "pchw://connect?ip=192.168.1.50&port=8765&token=secret")

    class _BrokenQr:
        def add_data(self, payload):
            return None

        def make(self, fit=True):
            raise RuntimeError("no display")

    monkeypatch.setattr(cli.qrcode, "QRCode", lambda **kwargs: _BrokenQr())

    cli.print_startup_banner("secret", "wss", True, "https://example.trycloudflare.com", 8765)

    output = capsys.readouterr().out
    assert "ACCESS TOKEN: secret" in output
    assert "SSL: enabled (wss://)" in output


def test_token_persists_across_calls(tmp_path):
    first = load_or_create_token(tmp_path)
    second = load_or_create_token(tmp_path)

    assert first == second
    assert (tmp_path / "token").read_text(encoding="utf-8").strip() == first


def test_token_file_mode_is_0600(tmp_path):
    load_or_create_token(tmp_path)

    mode = (tmp_path / "token").stat().st_mode & 0o777
    assert mode == 0o600


def test_explicit_token_argument_still_wins(monkeypatch):
    import cli

    touched = []
    monkeypatch.setattr(cli, "load_or_create_token", lambda d: touched.append(d))

    captured = {}
    monkeypatch.setattr(cli, "build_app", lambda **kw: captured.update(kw) or object())
    monkeypatch.setattr(cli.asyncio, "run", lambda coro, *a, **k: coro.close())

    class _Manager:
        url = None
        last_error = None

        def stop(self):
            pass

    monkeypatch.setattr(cli, "TunnelManager", lambda **kw: _Manager())
    monkeypatch.setattr(sys, "argv", ["pchw", "--token", "explicit-secret-123"])

    cli.main()

    assert touched == [], "load_or_create_token must not run when --token is given"
    assert captured.get("token") == "explicit-secret-123"


def test_sigterm_stops_server_within_timeout():
    # BULGU-37: SIGTERM must stop the server (and run cleanup) promptly;
    # today the signal is unhandled outside uvicorn and the process is
    # killed outright (rc=-15) without manager.stop() ever running.
    server_dir = Path(__file__).resolve().parent.parent
    proc = subprocess.Popen(
        [sys.executable, "main.py", "--simulate", "--port", "0"],
        cwd=str(server_dir),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        time.sleep(2.0)  # let it bind and start serving
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=5)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
    assert proc.returncode == 0, f"server did not exit cleanly on SIGTERM (rc={proc.returncode})"
