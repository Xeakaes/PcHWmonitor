import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app as app_module  # noqa: E402
from app import build_app  # noqa: E402


@pytest.fixture
def client():
    app = build_app(simulate=True)
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def no_presentmon_binary(monkeypatch):
    monkeypatch.setattr(app_module, "_presentmon_path", lambda: "/nonexistent/PresentMon64.exe")


def test_build_app_http_source_uses_http_adapter():
    app = build_app(source="http")
    assert app.state.welcome.source == "librehardwaremonitor"


def test_build_app_lib_source_requests_dll():
    app = build_app(source="lib")
    assert app.state.welcome.source == "lhm-lib"


def test_build_app_auto_constructs_lhm_lib_adapter_at_most_once(monkeypatch):
    # BULGU-39: build_app(source="auto") must resolve the LhmLibAdapter once,
    # not once for the availability check and once for use.
    constructions = {"count": 0}

    class _CountingLhmLibAdapter:
        def __init__(self, lib_dir=None):
            constructions["count"] += 1

        def fetch(self):
            return None

    monkeypatch.setattr(app_module, "LhmLibAdapter", _CountingLhmLibAdapter)
    build_app(source="auto")
    assert constructions["count"] <= 1, (
        f"LhmLibAdapter constructed {constructions['count']} times; expected at most once"
    )


def test_auto_on_posix_selects_linux_source(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    app = build_app(source="auto")
    assert app.state.welcome.source == "linux"


def test_auto_on_windows_still_prefers_lhm_lib(monkeypatch):
    # Focus #1: win32 auto still resolves lib -> http exactly as before.
    monkeypatch.setattr(sys, "platform", "win32")
    constructions = {"count": 0}

    class _AvailableLhmLibAdapter:
        def __init__(self, lib_dir=None):
            constructions["count"] += 1

        def fetch(self):
            return None

    monkeypatch.setattr(app_module, "LhmLibAdapter", _AvailableLhmLibAdapter)
    app = build_app(source="auto")
    assert app.state.welcome.source == "lhm-lib"
    assert constructions["count"] == 1


def test_auto_on_windows_falls_back_to_http_without_dll(monkeypatch):
    # Focus #1 / Focus #2: win32 auto without the DLL must fall back to http.
    # The lib-unavailable branch is not pinned by the lib-available test above.
    monkeypatch.setattr(sys, "platform", "win32")
    constructions = {"count": 0}

    class _UnavailableLhmLibAdapter:
        def __init__(self, lib_dir=None):
            constructions["count"] += 1
            raise RuntimeError("no dll on this box")

    monkeypatch.setattr(app_module, "LhmLibAdapter", _UnavailableLhmLibAdapter)
    app = build_app(source="auto")
    assert app.state.welcome.source == "librehardwaremonitor"
    assert constructions["count"] == 1


def test_source_linux_forced_on_any_platform(monkeypatch):
    # --source linux is an explicit choice and works even on win32.
    monkeypatch.setattr(sys, "platform", "win32")
    app = build_app(source="linux")
    assert app.state.welcome.source == "linux"


def test_auto_never_constructs_lhm_on_posix(monkeypatch):
    # Focus #5: POSIX auto must never import/construct clr/LHM.
    monkeypatch.setattr(sys, "platform", "linux")
    constructions = {"count": 0}

    class _CountingLhmLibAdapter:
        def __init__(self, lib_dir=None):
            constructions["count"] += 1

        def fetch(self):
            return None

    monkeypatch.setattr(app_module, "LhmLibAdapter", _CountingLhmLibAdapter)
    app = build_app(source="auto")
    assert app.state.welcome.source == "linux"
    assert constructions["count"] == 0


def test_build_app_simulate_uses_simulator():
    app = build_app(simulate=True)
    assert app.state.welcome.source == "simulator"


def test_build_app_passes_sample_interval_to_system_adapter(monkeypatch):
    # Regression guard for app.py:123: build_app must forward interval_ms
    # (converted to seconds) to SystemAdapter. If that line is reverted to a
    # bare SystemAdapter() the interval is lost and this test fails.
    captured: dict[str, float] = {}

    class _StubSystemAdapter:
        def __init__(self, interval: float = 1.0, _psutil=None):
            captured["interval"] = interval
            self._interval = interval

        def sample(self):
            return None, None

    monkeypatch.setattr(app_module, "SystemAdapter", _StubSystemAdapter)
    app = build_app(simulate=False, interval_ms=500)
    assert app is not None
    assert captured["interval"] == 0.5


def test_build_app_accepts_fps_process_arg():
    app = build_app(simulate=True, fps_process="game.exe")
    assert app.state.fps_process == "game.exe"


def test_ws_accepts_clients_without_origin():
    app = build_app(simulate=True)
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            welcome = ws.receive_json()
            assert welcome["type"] == "welcome"


def test_ws_rejects_browser_origin():
    app = build_app(simulate=True)
    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect) as excinfo:
            with client.websocket_connect("/ws", headers={"Origin": "https://evil.example"}):
                pass
        assert excinfo.value.code == 1008


def test_ws_with_token_accepts_correct_token():
    app = build_app(simulate=True, token="sekret")
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "auth", "token": "sekret"})
            welcome = ws.receive_json()
            assert welcome["type"] == "welcome"


def test_ws_with_token_rejects_wrong_token():
    app = build_app(simulate=True, token="sekret")
    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect) as excinfo:
            with client.websocket_connect("/ws") as ws:
                ws.send_json({"type": "auth", "token": "wrong"})
                ws.receive_json()
        assert excinfo.value.code == 1008


def test_ws_with_token_times_out_without_auth():
    app = build_app(simulate=True, token="sekret", auth_timeout=0.1)
    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect) as excinfo:
            with client.websocket_connect("/ws") as ws:
                ws.receive_json()
        assert excinfo.value.code == 1008


def test_auth_accepts_unicode_token():
    # BULGU-19: non-ASCII token (Turkish) must round-trip, not crash.
    app = build_app(simulate=True, token="şifre123")
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "auth", "token": "şifre123"})
            welcome = ws.receive_json()
            assert welcome["type"] == "welcome"


def test_auth_rejects_non_object_frames():
    # BULGU-19: "[]" and binary frames must return False, never raise out of
    # _authenticated.
    app = build_app(simulate=True, token="sekret")
    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect) as excinfo:
            with client.websocket_connect("/ws") as ws:
                ws.send_text("[]")
                ws.receive_json()
        assert excinfo.value.code == 1008

    app = build_app(simulate=True, token="sekret")
    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect) as excinfo:
            with client.websocket_connect("/ws") as ws:
                ws.send_bytes(b"\x89PNG\r\n\x1a\n")
                ws.receive_json()
        assert excinfo.value.code == 1008


def test_auth_rejects_wrong_shapes():
    # BULGU-19: missing "type" and non-str "token" must reject cleanly.
    app = build_app(simulate=True, token="sekret")
    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect) as excinfo:
            with client.websocket_connect("/ws") as ws:
                ws.send_json({"token": "sekret"})
                ws.receive_json()
        assert excinfo.value.code == 1008

    app = build_app(simulate=True, token="sekret")
    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect) as excinfo:
            with client.websocket_connect("/ws") as ws:
                ws.send_json({"type": "auth", "token": 123})
                ws.receive_json()
        assert excinfo.value.code == 1008


def test_rate_limit_counts_before_auth_and_refunds_on_success():
    # BULGU-12: attempts are counted before auth and refunded on success.
    from app import _MAX_CONNS_PER_MIN, _conn_attempts, _refund_attempt, _reserve_attempt

    ip = "testclient"  # TestClient resolves ws.client.host to "testclient"
    app = build_app(simulate=True, token="sekret")

    _conn_attempts.clear()
    max_conns = _MAX_CONNS_PER_MIN  # 10

    # 1) MAX attempts succeed, the (MAX + 1)-th hits the cap.
    for _ in range(max_conns):
        assert _reserve_attempt(ip) is not None
    assert _reserve_attempt(ip) is None

    # 2) a successful auth round-trip refunds its reservation:
    #    N - 1 failed attempts plus one success leaves one fewer entry
    #    than the number of attempts made.
    _conn_attempts.clear()
    attempts = 5
    for _ in range(attempts - 1):
        assert _reserve_attempt(ip) is not None
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "auth", "token": "sekret"})
            assert ws.receive_json()["type"] == "welcome"
    assert len(_conn_attempts[ip]) == attempts - 1

    _conn_attempts.clear()


def test_health_returns_ok_only_and_docs_disabled(client):
    res = client.get("/health")
    assert res.json() == {"ok": True}
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
