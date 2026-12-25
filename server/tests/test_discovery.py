"""Tests for the UDP broadcast discovery module (BULGU-26)."""

import json
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import discovery  # noqa: E402


def test_get_local_ip_sets_so_broadcast(monkeypatch):
    """get_local_ip must set SO_BROADCAST before connecting to the broadcast
    address, otherwise the OS can reject connect() and yield 127.0.0.1."""
    captured = []

    class FakeSocket:
        def __init__(self, *args, **kwargs):
            pass

        def setsockopt(self, level, optname, value):
            captured.append((level, optname, value))

        def connect(self, address):
            pass

        def getsockname(self):
            return ("10.0.0.7", 12345)

        def close(self):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(socket, "socket", FakeSocket)

    ip = discovery.get_local_ip()

    assert ip == "10.0.0.7"
    assert any(
        level == socket.SOL_SOCKET and optname == socket.SO_BROADCAST
        for level, optname, _ in captured
    ), f"SO_BROADCAST not set; calls: {captured}"


def test_broadcast_payload_recomputes_ip_each_tick(monkeypatch):
    """Each broadcast tick must recompute best_lan_ip() so the payload ip follows
    DHCP/Wi-Fi changes instead of being cached once at startup."""
    sent = []

    class FakeSocket:
        def __init__(self, *args, **kwargs):
            pass

        def setsockopt(self, *args, **kwargs):
            pass

        def sendto(self, data, address):
            sent.append((data, address))

        def close(self):
            pass

    monkeypatch.setattr(socket, "socket", FakeSocket)
    monkeypatch.setattr(discovery, "BROADCAST_INTERVAL", 0.05)

    ips = iter(["10.0.0.1", "10.0.0.2", "10.0.0.3"])
    monkeypatch.setattr(discovery, "best_lan_ip", lambda: next(ips))

    thread = discovery.start_broadcast(8080, "test-server")
    try:
        deadline = time.time() + 5
        # One tick can emit several packets (255.255.255.255 + .255 +
        # per-interface broadcasts), so wait until the IP actually changes
        # across ticks instead of counting packets.
        while True:
            ips_seen = [json.loads(data)["ip"] for data, _ in sent]
            if "10.0.0.2" in ips_seen:
                break
            if time.time() > deadline:
                break
            time.sleep(0.02)
    finally:
        thread.stop_event.set()
        thread.join(timeout=5)

    assert not thread.is_alive()
    ips_seen = [json.loads(data)["ip"] for data, _ in sent]
    assert ips_seen[0] == "10.0.0.1", ips_seen
    assert "10.0.0.2" in ips_seen, ips_seen
