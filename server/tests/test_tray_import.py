"""Import-safety probe for server.tray.

``import tray`` must never raise even on a headless box: module top-level must
not import pystray / PIL / tkinter. The availability probe ``try_run_tray()``
must return a bool without raising, and a forced-unavailable backend must yield
False so cli.py falls back to headless with
``tray unavailable (%s); running headless``.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tray  # noqa: E402 — must import cleanly with no display stack


def test_import_tray_never_raises():
    assert callable(tray.try_run_tray)


def test_try_run_tray_returns_bool_without_raising():
    assert isinstance(tray.try_run_tray(), bool)


def test_try_run_tray_false_when_backend_forced_unavailable(monkeypatch):
    monkeypatch.setattr(tray, "_tray_backends_available", lambda: False)
    assert tray.try_run_tray() is False


def test_connection_payload_prefers_tunnel(monkeypatch):
    monkeypatch.setattr("discovery.best_lan_ip", lambda: "192.168.1.50")
    assert tray.connection_payload(8765, "secret", "https://example.trycloudflare.com/path") == (
        "pchw://connect?hostname=example.trycloudflare.com&token=secret"
    )


def test_connection_payload_falls_back_to_lan(monkeypatch):
    monkeypatch.setattr("discovery.best_lan_ip", lambda: "192.168.1.50")
    assert tray.connection_payload(8765, "secret", "https:///missing-host") == (
        "pchw://connect?ip=192.168.1.50&port=8765&token=secret"
    )
