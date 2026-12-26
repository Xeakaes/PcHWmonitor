package com.Obscrum.pchwmonitor

import com.Obscrum.pchwmonitor.data.AppError
import com.Obscrum.pchwmonitor.data.network.ConnectionState
import com.Obscrum.pchwmonitor.data.network.WebSocketClient
import com.Obscrum.pchwmonitor.domain.model.WsMessage
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeoutOrNull
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.BufferedReader
import java.io.IOException
import java.io.InputStreamReader
import java.net.ServerSocket
import java.net.Socket
import java.security.MessageDigest
import java.util.Base64

class WebSocketClientTest {
    private var server: ServerSocket? = null
    private var client: WebSocketClient? = null

    @After
    fun tearDown() {
        client?.disconnect()
        client = null
        try {
            server?.close()
        } catch (_: Exception) {
        }
        server = null
    }

    /**
     * BULGU-08: disconnect() then connect() must neutralize the old socket's
     * callbacks. A delayed onFailure of the old socket must neither clobber the
     * new loop's state nor open another socket.
     */
    @Test
    fun `stale failure of old socket cannot clobber new session or open another socket`() {
        val fake = FakeOkHttpClient()
        val c = WebSocketClient(okHttp = fake)
        client = c

        c.connect("ws://127.0.0.1:9/", null)
        waitUntil(condition = { fake.opened.size >= 1 })
        val oldSocket = fake.sockets[0]
        oldSocket.open() // handshake completes; state -> CONNECTED (session 1)

        c.disconnect()
        c.connect("ws://127.0.0.1:9/", null)
        waitUntil(condition = { fake.opened.size >= 2 })
        val newSocket = fake.sockets[1]
        newSocket.open() // handshake completes; state -> CONNECTED (session 2)

        // Stale callback from the old socket, after the reconnect.
        oldSocket.fail(IOException("stale failure"))

        Thread.sleep(2000)
        assertEquals("stale callback must not open another socket", 2, fake.opened.size)
        assertEquals(
            "stale callback must not clobber the new session's state",
            ConnectionState.CONNECTED,
            c.connectionState.value,
        )
    }

    @Test
    fun `connectionState stays CONNECTING until handshake completes`() {
        val srv = ServerSocket(0)
        server = srv
        val accepted = mutableListOf<Socket>()
        Thread {
            try {
                while (!srv.isClosed) {
                    val s = srv.accept()
                    synchronized(accepted) { accepted.add(s) }
                }
            } catch (_: Exception) {
            }
        }.apply { isDaemon = true; start() }

        val c = WebSocketClient()
        client = c
        c.connect("ws://127.0.0.1:${srv.localPort}/", null)

        var sawConnected = false
        val deadline = System.currentTimeMillis() + 3000
        while (System.currentTimeMillis() < deadline) {
            if (c.connectionState.value == ConnectionState.CONNECTED) {
                sawConnected = true
                break
            }
            Thread.sleep(50)
        }
        assertFalse(
            "Must not report CONNECTED before the WS handshake completes",
            sawConnected,
        )
        assertEquals(ConnectionState.CONNECTING, c.connectionState.value)
        synchronized(accepted) { accepted.forEach { it.close() } }
    }

    @Test
    fun `connectionState becomes CONNECTED after successful handshake`() {
        val srv = ServerSocket(0)
        server = srv
        Thread {
            try {
                val s = srv.accept()
                val inp = BufferedReader(InputStreamReader(s.getInputStream()))
                var key = ""
                while (true) {
                    val line = inp.readLine() ?: break
                    if (line.startsWith("Sec-WebSocket-Key:", ignoreCase = true)) {
                        key = line.substringAfter(":").trim()
                    }
                    if (line.isEmpty()) break
                }
                val guid = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
                val sha = MessageDigest.getInstance("SHA-1").digest((key + guid).toByteArray())
                val accept = Base64.getEncoder().encodeToString(sha)
                val resp = "HTTP/1.1 101 Switching Protocols\r\n" +
                    "Upgrade: websocket\r\n" +
                    "Connection: Upgrade\r\n" +
                    "Sec-WebSocket-Accept: $accept\r\n\r\n"
                s.getOutputStream().write(resp.toByteArray())
                s.getOutputStream().flush()
                while (!srv.isClosed) Thread.sleep(200)
                s.close()
            } catch (_: Exception) {
            }
        }.apply { isDaemon = true; start() }

        val c = WebSocketClient()
        client = c
        c.connect("ws://127.0.0.1:${srv.localPort}/", null)

        val deadline = System.currentTimeMillis() + 5000
        while (System.currentTimeMillis() < deadline &&
            c.connectionState.value != ConnectionState.CONNECTED
        ) {
            Thread.sleep(50)
        }
        assertEquals(
            "A completed handshake must reach CONNECTED",
            ConnectionState.CONNECTED,
            c.connectionState.value,
        )
    }

    /**
     * BULGU-09 (a): server closes with 1008 (token rejected) -> TokenRequired
     * within ~1s, state ends DISCONNECTED.
     */
    @Test
    fun `server close 1008 emits TokenRequired and ends DISCONNECTED`() {
        val fake = FakeOkHttpClient()
        val c = WebSocketClient(okHttp = fake)
        client = c

        c.connect("ws://127.0.0.1:9/", null)
        waitUntil(condition = { fake.opened.size >= 1 })
        val socket = fake.sockets[0]
        socket.open() // handshake completes -> CONNECTED

        val rejection = awaitMessage(
            client = c,
            timeoutMs = 2000,
            predicate = { it is WsMessage.ParseFailure && it.error == AppError.TokenRequired },
            emit = { socket.serverClosing(1008, "token required") },
        )

        assertNotNull("1008 close must emit TokenRequired", rejection)
        assertTrue(
            "onClosing must answer close(1000)",
            socket.closeCalls.contains(Pair(1000, null as String?)),
        )
        assertEquals(
            "state must end DISCONNECTED",
            ConnectionState.DISCONNECTED,
            c.connectionState.value,
        )
    }

    /**
     * BULGU-09 (b): every attempt completes the handshake (so pre-fix resets
     * backoff to 1s on every open) but no data ever flows, so post-fix backoff
     * grows monotonically, capped at 30s.
     */
    @Test
    fun `backoff grows across failed attempts instead of resetting`() {
        val fake = FakeOkHttpClient()
        val c = WebSocketClient(okHttp = fake)
        client = c
        c.connect("ws://127.0.0.1:9/", null)

        // Handshake completes each time, but the server closes without sending
        // data, so session.opened never becomes true and backoff must keep
        // growing instead of resetting to 1s on every open.
        repeat(3) { i ->
            waitUntil(condition = { fake.opened.size >= i + 1 }, timeoutMs = 10000)
            fake.sockets[i].open()
            fake.sockets[i].serverCloses(1000, "going away")
        }
        waitUntil(condition = { fake.opened.size >= 4 }, timeoutMs = 15000)
        c.disconnect()

        val intervals = (1 until fake.openedAt.size).map { fake.openedAt[it] - fake.openedAt[it - 1] }
        assertTrue("expected at least 3 intervals, got ${intervals.size}", intervals.size >= 3)
        assertTrue("backoff must grow monotonically: $intervals",
            intervals.zipWithNext { a, b -> a < b }.all { it })
        assertTrue("every interval must stay within the 30s cap: $intervals",
            intervals.all { it in 1L..30_000L })
        assertTrue("first interval must be ~1s: $intervals", intervals[0] in 500L..3000L)
    }

    /**
     * Subscribes to `client.messages`, then runs `emit` (a fake close/failure)
     * while subscribed so the synchronous `tryEmit` cannot be missed, and
     * returns the first message matching `predicate` within `timeoutMs`.
     */
    private fun awaitMessage(
        client: WebSocketClient,
        timeoutMs: Long = 2000,
        predicate: (WsMessage) -> Boolean,
        emit: () -> Unit,
    ): WsMessage? {
        var result: WsMessage? = null
        var subscribed = false
        runBlocking {
            val job = launch {
                subscribed = true
                result = client.messages.first { predicate(it) }
            }
            withTimeoutOrNull(timeoutMs) { while (!subscribed && isActive) delay(10) }
            emit()
            withTimeoutOrNull(timeoutMs) { job.join() }
        }
        return result
    }

    private fun waitUntil(condition: () -> Boolean, timeoutMs: Long = 5000) {
        val deadline = System.currentTimeMillis() + timeoutMs
        while (System.currentTimeMillis() < deadline && !condition()) {
            Thread.sleep(10)
        }
        assertTrue("timed out waiting for condition", condition())
    }

    private class FakeOkHttpClient : OkHttpClient() {
        val opened = mutableListOf<Pair<Request, WebSocketListener>>()
        // Wall-clock moment each connect attempt started, to observe backoff.
        val openedAt = mutableListOf<Long>()
        val sockets = mutableListOf<FakeWebSocket>()

        override fun newWebSocket(request: Request, listener: WebSocketListener): WebSocket {
            opened.add(request to listener)
            openedAt.add(System.currentTimeMillis())
            val socket = FakeWebSocket(listener)
            sockets.add(socket)
            return socket
        }
    }

    private class FakeWebSocket(private val listener: WebSocketListener) : WebSocket {
        override fun request(): Request = Request.Builder().url("http://localhost/").build()
        override fun queueSize(): Long = 0
        override fun send(text: String): Boolean = true
        override fun send(bytes: ByteString): Boolean = true
        // Records every close() the client answers with, so tests can assert the
        // onClosing -> close(1000) response happened even though connectLoop's
        // finally block later calls close(1000, "client closing") on the same
        // socket (which would overwrite a single lastClose slot).
        val closeCalls = mutableListOf<Pair<Int, String?>>()
        override fun close(code: Int, reason: String?): Boolean {
            closeCalls += code to reason
            return true
        }
        override fun cancel() {
        }

        fun open() = listener.onOpen(this, dummyResponse())
        // Simulate the server initiating a close handshake: onClosing only
        // (onClosed is skipped so the onClosing -> close(1000) path is what
        // runs). Driving onClosing alone fails on base code, which has no
        // onClosing override.
        fun serverClosing(code: Int, reason: String) = listener.onClosing(this, code, reason)
        // Simulate the full server close handshake (onClosing then onClosed).
        fun serverCloses(code: Int, reason: String) {
            listener.onClosing(this, code, reason)
            listener.onClosed(this, code, reason)
        }
        fun fail(t: Throwable) = listener.onFailure(this, t, dummyResponse())

        private fun dummyResponse(): Response = Response.Builder()
            .request(Request.Builder().url("http://localhost/").build())
            .protocol(Protocol.HTTP_1_1)
            .code(200)
            .message("OK")
            .build()
    }
}
