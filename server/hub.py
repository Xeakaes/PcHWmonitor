import asyncio
import logging
import time

from fastapi import WebSocket

logger = logging.getLogger("pchw.hub")


class Hub:
    def __init__(self, sample, interval_ms: int = 1000, send_timeout: float = 2.0):
        self._sample = sample
        self._interval = interval_ms / 1000.0
        self._send_timeout = send_timeout
        self._clients: set[WebSocket] = set()
        self._sending: set[WebSocket] = set()
        self._closing: set[asyncio.Task] = set()
        self._last_error_at = 0.0

    def register(self, ws: WebSocket) -> None:
        self._clients.add(ws)

    def unregister(self, ws: WebSocket) -> None:
        self._clients.discard(ws)
        self._sending.discard(ws)

    @property
    def client_count(self) -> int:
        return len(self._clients)

    async def tick_forever(self) -> None:
        try:
            while True:
                started = time.monotonic()
                try:
                    await self._broadcast_current()
                except Exception:
                    # CancelledError is a BaseException; shutdown is unaffected.
                    logger.exception("broadcast tick failed; continuing")
                elapsed = time.monotonic() - started
                await asyncio.sleep(max(0.05, self._interval - elapsed))
        except asyncio.CancelledError:
            # BULGU-37: bound slow-client close tasks so the tick task's
            # cancellation never orphans them for the event loop.
            await self.shutdown()
            raise

    async def shutdown(self) -> None:
        """Wait for outstanding slow-client close tasks, bounded by send_timeout.

        Called on shutdown (and from tick_forever's cancellation path) so
        `_closing` never leaves pending reader/close tasks behind.
        """
        tasks = [task for task in self._closing if not task.done()]
        if not tasks:
            return
        _, pending = await asyncio.wait(tasks, timeout=self._send_timeout)
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.wait(pending, timeout=self._send_timeout)

    async def _broadcast_current(self) -> None:
        # BULGU-34: do not sample the data source when there are no clients.
        if not self._clients:
            return
        message = await asyncio.to_thread(self._sample)
        if not message.available and time.monotonic() - self._last_error_at < 5.0:
            return
        if not message.available:
            self._last_error_at = time.monotonic()
            logger.warning("data source unavailable: %s", message.error)
        payload = message.model_dump_json()
        # Snapshot clients; skip any currently mid-send to avoid concurrent writes
        clients = [ws for ws in list(self._clients) if ws not in self._sending]
        if not clients:
            return
        results = await asyncio.gather(
            *(self._send_one(ws, payload) for ws in clients),
            return_exceptions=True,
        )
        for ws, result in zip(clients, results):
            if isinstance(result, BaseException):
                logger.debug("client send crashed: %r", result)
                self.unregister(ws)
            elif result is False:
                self.unregister(ws)

    async def _send_one(self, ws: WebSocket, payload: str) -> bool:
        """Deliver one frame; False marks a dead connection."""
        self._sending.add(ws)
        try:
            await asyncio.wait_for(ws.send_text(payload), timeout=self._send_timeout)
            return True
        except asyncio.TimeoutError:
            logger.warning("slow client timed out, disconnecting")
            # Close may block on the same stalled socket; do not await it in the tick.
            task = asyncio.create_task(self._close_quietly(ws))
            self._closing.add(task)
            task.add_done_callback(self._closing.discard)
            return False
        except Exception as exc:
            logger.debug("send failed, dropping client: %s", exc)
            return False
        finally:
            self._sending.discard(ws)

    async def _close_quietly(self, ws: WebSocket) -> None:
        """Close a timed-out client without blocking the broadcast tick."""
        try:
            await asyncio.wait_for(
                ws.close(code=1008, reason="slow client"), timeout=self._send_timeout
            )
        except Exception:
            pass
