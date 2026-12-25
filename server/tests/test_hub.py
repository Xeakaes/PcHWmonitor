import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hub import Hub  # noqa: E402
from schema import StatusMessage  # noqa: E402


class FakeWs:
    def __init__(self, delay: float = 0.0):
        self.delay = delay
        self.sent = []

    async def send_text(self, payload: str) -> None:
        if self.delay:
            await asyncio.sleep(self.delay)
        self.sent.append(payload)


def _message() -> StatusMessage:
    return StatusMessage(timestamp=1234, available=True)


def test_broadcast_reaches_all_clients():
    hub = Hub(sample=_message, interval_ms=1000)
    a, b = FakeWs(), FakeWs()
    hub.register(a)
    hub.register(b)

    asyncio.run(hub._broadcast_current())

    assert a.sent == [_message().model_dump_json()]
    assert b.sent == [_message().model_dump_json()]


def test_slow_client_does_not_block_fast_clients():
    hub = Hub(sample=_message, interval_ms=1000, send_timeout=0.02)
    slow = FakeWs(delay=0.5)
    fast = FakeWs()
    hub.register(slow)
    hub.register(fast)

    asyncio.run(hub._broadcast_current())

    assert fast.sent == [_message().model_dump_json()]
    assert slow.sent == []
    # slow client is disconnected on timeout to prevent resource waste
    assert hub.client_count == 1


def test_failed_client_is_unregistered():
    hub = Hub(sample=_message, interval_ms=1000)
    bad = FakeWs()

    async def boom():
        raise ConnectionError("socket gone")

    bad.send_text = boom
    hub.register(bad)

    asyncio.run(hub._broadcast_current())

    assert hub.client_count == 0


def test_sample_exception_does_not_stop_broadcast_loop():
    calls = {"n": 0}
    ws = FakeWs()

    def sample():
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("transient sample failure")
        return _message()

    hub = Hub(sample=sample, interval_ms=10, send_timeout=0.02)
    hub.register(ws)

    async def run():
        task = asyncio.create_task(hub.tick_forever())
        await asyncio.sleep(0.3)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(run())

    assert calls["n"] >= 2, "tick loop should keep ticking after a sample error"
    assert ws.sent, "later ticks should still broadcast to connected clients"


def test_slow_client_does_not_block_others_beyond_send_timeout():
    class HangCloseWs(FakeWs):
        async def close(self, code=None, reason=None):
            await asyncio.sleep(10)  # a stalled socket must not block the tick

    hub = Hub(sample=_message, interval_ms=1000, send_timeout=0.05)
    slow = HangCloseWs(delay=1.0)
    fast = FakeWs()
    hub.register(slow)
    hub.register(fast)

    started = time.monotonic()
    asyncio.run(hub._broadcast_current())
    elapsed = time.monotonic() - started

    assert fast.sent == [_message().model_dump_json()]
    assert slow.sent == []
    # slow client is disconnected on timeout to prevent resource waste
    assert hub.client_count == 1
    assert slow not in hub._clients
    assert elapsed < 0.5, f"tick blocked for {elapsed:.2f}s, beyond send_timeout"


def test_no_clients_means_no_sampling():
    calls = {"n": 0}

    def sample():
        calls["n"] += 1
        return _message()

    hub = Hub(sample=sample, interval_ms=1000)
    asyncio.run(hub._broadcast_current())

    assert calls["n"] == 0, "data source must not be sampled while idle"


def test_shutdown_bounds_orphaned_close_tasks():
    # BULGU-37: a reader task still pending at close must be awaited/cancelled
    # within send_timeout, never left for the event loop.
    class StallCloseWs(FakeWs):
        async def close(self, code=None, reason=None):
            await asyncio.sleep(30)  # simulates a stalled socket close

    hub = Hub(sample=_message, interval_ms=50, send_timeout=0.05)
    slow = StallCloseWs(delay=1.0)
    hub.register(slow)

    async def run() -> None:
        tick = asyncio.create_task(hub.tick_forever())
        while not hub._closing:
            await asyncio.sleep(0.01)
        pending = list(hub._closing)
        assert pending, "expected a pending slow-client close task"
        started = time.monotonic()
        await hub.shutdown()
        elapsed = time.monotonic() - started
        assert elapsed < 1.0, f"shutdown took {elapsed:.2f}s, beyond send_timeout"
        assert all(task.done() for task in pending), "pending close tasks must be done"
        tick.cancel()
        try:
            await tick
        except asyncio.CancelledError:
            pass

    asyncio.run(run())
