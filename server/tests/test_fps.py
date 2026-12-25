import sys
import threading
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from adapters.fps import PresentMonFps, compute_fps, parse_csv_line  # noqa: E402


HEADER = "Application,ProcessID,SwapChainAddress,Runtime,msBetweenPresents,PresentMode,TimeInSeconds"


def test_parse_csv_line_extracts_application_and_frame_time():
    line = "game.exe,1234,0x1,DXGI,16.7,Hardware: Independent Flip,1.000"
    app, frame_ms = parse_csv_line(HEADER.split(","), line)
    assert app == "game.exe"
    assert abs(frame_ms - 16.7) < 1e-9


def test_parse_csv_line_rejects_garbage():
    assert parse_csv_line(HEADER.split(","), "not a csv line") is None
    assert parse_csv_line(HEADER.split(","), "a,b,c") is None
    assert parse_csv_line(HEADER.split(","), "game.exe,1,2,3,abc,4,5") is None


def test_parse_csv_line_missing_column_returns_none():
    header = "Application,ProcessID,PresentMode"
    assert parse_csv_line(header.split(","), "game.exe,1234,Flip") is None


def test_parses_presentmon_2x_header():
    header = "Application,ProcessID,PresentMode,MsBetweenPresents".split(",")
    assert parse_csv_line(header, "game.exe,42,Hardware: Independent Flip,6.94") == ("game.exe", 6.94)


def test_read_detects_2x_header_case_insensitively():
    # Drives the live reader path (_read) end-to-end with a 2.x header
    # ("MsBetweenPresents", capital M). The exact-case check in _read must
    # miss it, so parse_csv_line never runs and nothing is captured.
    header = "Application,ProcessID,PresentMode,MsBetweenPresents"
    lines = [
        header + "\n",
        "game.exe,42,Hardware: Independent Flip,6.94\n",
    ]
    adapter = PresentMonFps("presentmon.exe")
    live = _LiveStdout(lines)
    adapter._proc = _FakeProc(live)
    reader = threading.Thread(target=adapter._read, daemon=True)
    reader.start()
    deadline = time.monotonic() + 2.0
    captured = None
    while time.monotonic() < deadline:
        if adapter._entries:
            captured = adapter._entries[-1]
            break
        time.sleep(0.005)
    live._done = True
    reader.join(timeout=2.0)
    assert captured is not None, "2.x header was not detected; parse_csv_line never ran"
    assert captured[0] == "game.exe"
    assert captured[2] == 6.94


def test_compute_fps_returns_none_for_few_entries():
    assert compute_fps([("game.exe", time.monotonic(), 16.7)], time.monotonic()) is None


def test_compute_fps_math():
    now = time.monotonic()
    slow = [("game.exe", now - 4.0 + i / 60, 16.7) for i in range(60)]   # older, inside 30 s window
    outlier = [("game.exe", now - 2.5, 200.0)]                           # in window, outside 2 s interval
    recent = [("game.exe", now - 1.9 + i * (1.9 / 30), 16.7) for i in range(30)]
    info = compute_fps(slow + outlier + recent, now)
    assert info is not None
    assert info.name == "game.exe"
    assert 55 <= info.current <= 62          # only the last ~2 s (16.7 ms frames)
    assert 50 <= info.avg <= 62              # 1703/91 = 18.71 ms -> 53.5 fps
    assert info.onePercentLow < info.avg     # the 200 ms outlier drags p99 down
    assert info.onePercentLow >= 4.0         # 1000/200 = 5 fps floor


def test_window_is_30s_regardless_of_frame_rate():
    now = time.monotonic()
    # 60 s of 240 fps frames (4.1667 ms): first 30 s are slow (50 ms) and must be excluded
    entries = []
    for i in range(14400):                      # 60 s at 240 fps
        ts = now - 60 + i / 240
        entries.append(("game.exe", ts, 50.0 if ts < now - 30 else 4.1667))
    info = compute_fps(entries, now)
    assert info is not None
    assert info.avg > 200                       # only the fast half counts (~240 fps)


def test_empty_window_returns_none():
    now = time.monotonic()
    entries = [("game.exe", now - 120 + i / 60, 16.7) for i in range(60)]  # all older than 30 s
    assert compute_fps(entries, now) is None


def test_irregular_frame_gaps_still_compute():
    now = time.monotonic()
    entries = [("game.exe", now - 10 + i * 0.5, 500.0) for i in range(20)]  # 2 fps, inside window
    info = compute_fps(entries, now)
    assert info is not None and 1.5 <= info.avg <= 2.5


def test_current_falls_back_to_last_two_when_interval_has_one_frame():
    now = time.monotonic()
    # exactly one frame inside the 2s interval; another older frame inside the 30s window
    entries = [
        ("game.exe", now - 10.0, 100.0),   # older, inside window, outside interval
        ("game.exe", now - 1.0, 20.0),     # only frame inside 2s interval
    ]
    info = compute_fps(entries, now)
    assert info is not None
    # interval has 1 frame -> fall back to frames[-2:] (both frames), mean 60 ms -> 16.7 fps
    assert info.current == 16.7


def test_compute_fps_reports_busiest_non_compositor_app():
    now = time.monotonic()
    # game.exe at 144 fps (~6.94 ms/frame) vs dwm.exe at 60 fps (~16.67 ms/frame),
    # interleaved over the last 10 s; a final dwm.exe frame makes it the last frame.
    entries = []
    t = now - 10.0
    while t <= now:
        entries.append(("game.exe", t, 1000.0 / 144.0))
        t += 1.0 / 144.0
    t = now - 10.0
    while t <= now:
        entries.append(("dwm.exe", t, 1000.0 / 60.0))
        t += 1.0 / 60.0
    entries.append(("dwm.exe", now, 1000.0 / 60.0))
    entries.sort(key=lambda e: e[1])
    info = compute_fps(entries, now)
    assert info is not None
    assert info.name == "game.exe"


class _FakeStdout:
    def __init__(self, lines):
        self._lines = lines

    def __iter__(self):
        return iter(self._lines)


class _LiveStdout:
    """Simulates a live pipe: yields lines, never EOFs until closed."""

    def __init__(self, lines):
        self._lines = list(lines)
        self._done = False

    def __iter__(self):
        return self

    def __next__(self):
        while True:
            if self._lines:
                return self._lines.pop(0)
            if self._done:
                raise StopIteration
            time.sleep(0.005)


class _FakeProc:
    def __init__(self, lines):
        self.stdout = _FakeStdout(lines)
        self.stderr = None

    def terminate(self):
        self.stdout = None

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.stdout = None


def test_read_eof_clears_entries_and_sample_returns_none():
    lines = [
        HEADER + "\n",
        "game.exe,1234,0x1,DXGI,16.7,Hardware: Independent Flip,1.000\n",
        "game.exe,1234,0x1,DXGI,16.7,Hardware: Independent Flip,1.100\n",
    ]
    adapter = PresentMonFps("presentmon.exe")
    adapter._proc = _FakeProc(lines)
    adapter._read()
    assert adapter._stop.is_set()
    assert not adapter._entries
    assert adapter.sample() is None


def test_read_handles_bom_and_trailing_whitespace_in_header():
    lines = [
        "\ufeff" + HEADER + "\r\n",
        "game.exe,1234,0x1,DXGI,16.7,Hardware: Independent Flip,1.000\n",
    ]
    adapter = PresentMonFps("presentmon.exe")
    adapter._proc = _FakeProc(lines)
    adapter._read()
    assert adapter._stop.is_set()
    assert not adapter._entries
    assert adapter.sample() is None


def test_sample_returns_none_after_stop_without_read():
    adapter = PresentMonFps("presentmon.exe")
    adapter._proc = _FakeProc([HEADER + "\n", "game.exe,1234,0x1,DXGI,16.7,Hardware: Independent Flip,1.000\n"])
    adapter.stop()
    assert adapter._stop.is_set()
    assert adapter.sample() is None


def test_adapter_restorable_after_eof_and_failed_start():
    lines = [
        HEADER + "\n",
        "game.exe,1234,0x1,DXGI,16.7,Hardware: Independent Flip,1.000\n",
        "game.exe,1234,0x1,DXGI,16.7,Hardware: Independent Flip,1.100\n",
    ]
    adapter = PresentMonFps("presentmon.exe")

    adapter._proc = _FakeProc(lines)
    adapter._read()
    assert adapter.sample() is None

    with mock.patch("adapters.fps.subprocess.Popen", side_effect=OSError("no presentmon")):
        assert adapter.start() is False
    assert not adapter._stop.is_set()
    assert adapter.sample() is None

    live = _LiveStdout(lines)
    adapter._proc = _FakeProc(live)
    reader = threading.Thread(target=adapter._read, daemon=True)
    reader.start()
    deadline = time.monotonic() + 2.0
    while len(adapter._entries) < 2 and time.monotonic() < deadline:
        time.sleep(0.005)
    info = adapter.sample()
    assert info is not None
    assert info.name == "game.exe"
    assert info.current > 0
    live._done = True
    reader.join(timeout=2.0)
    assert adapter.sample() is None
