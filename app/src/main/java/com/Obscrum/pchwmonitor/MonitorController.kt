package com.Obscrum.pchwmonitor

import com.Obscrum.pchwmonitor.data.AppError
import com.Obscrum.pchwmonitor.data.local.HistoryStore
import com.Obscrum.pchwmonitor.data.network.ConnectionState
import com.Obscrum.pchwmonitor.data.network.WsClient
import com.Obscrum.pchwmonitor.domain.model.SystemStatus
import com.Obscrum.pchwmonitor.domain.model.WsMessage
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

class MonitorController(
    private val client: WsClient,
    private val history: HistoryStore,
    private val scope: CoroutineScope,
    private val pcId: String = "default",
    private val recordIntervalMs: Long = 5_000L,
) {
    val connection: StateFlow<ConnectionState> = client.connectionState

    private val _status = MutableStateFlow<SystemStatus?>(null)
    val status: StateFlow<SystemStatus?> = _status.asStateFlow()

    private val _lastError = MutableStateFlow<AppError?>(null)
    val lastError: StateFlow<AppError?> = _lastError.asStateFlow()

    private val _certHash = MutableStateFlow<String?>(null)
    val certHash: StateFlow<String?> = _certHash.asStateFlow()

    private var currentUrl: String? = null
    private var currentToken: String? = null
    private var lastRecordedAt = Long.MIN_VALUE

    internal var startJob: Job? = null

    fun start() {
        startJob = scope.launch {
            client.messages.collect { message ->
                when (message) {
                    is WsMessage.Status -> {
                        _status.value = message.status
                        if (message.status.available) {
                            _lastError.value = null
                            val now = message.status.timestamp
                            val firstRecord = lastRecordedAt == Long.MIN_VALUE
                            if (firstRecord || now - lastRecordedAt >= recordIntervalMs) {
                                try {
                                    history.record(message.status, pcId)
                                    lastRecordedAt = now
                                } catch (e: Exception) {
                                    _lastError.value = AppError.HistoryWriteFailed
                                }
                            }
                        } else {
                            _lastError.value = message.status.error?.let { AppError.ServerMessage(it) } ?: AppError.DataUnavailable
                        }
                    }
                    is WsMessage.Welcome -> Unit
                    is WsMessage.ParseFailure -> _lastError.value = message.error ?: AppError.ServerMessage(message.reason)
                    is WsMessage.CertUntrusted -> _certHash.value = message.certHash
                }
            }
        }
    }

    fun connect(ip: String, port: Int, token: String? = null, useTls: Boolean = false, hostname: String? = null) {
        // If hostname is set (e.g. Cloudflare tunnel), use it directly; otherwise the ip is the target host.
        val target = if (!hostname.isNullOrBlank()) hostname.trim() else ip.trim()
        // Plaintext sockets may only reach private hosts, no matter whether the host came from the ip
        // or the hostname field. TLS is intentionally not host-gated (any host allowed). Refuse before
        // building the URL so no socket is dialed.
        if (!useTls && !isPrivateHost(target)) {
            _lastError.value = AppError.AddressInvalid
            return
        }
        val scheme = if (useTls) "wss" else "ws"
        val url = if (!hostname.isNullOrBlank()) {
            "$scheme://$target/ws"
        } else {
            "$scheme://$target:$port/ws"
        }
        if (url == currentUrl && token == currentToken) return
        currentUrl = url
        currentToken = token
        client.disconnect()
        client.connect(url, token)
    }

    fun disconnect() {
        currentUrl = null
        currentToken = null
        client.disconnect()
    }

    fun dispose() {
        startJob?.cancel()
        disconnect()
    }

    companion object {
        internal fun isPrivateHost(host: String): Boolean {
            val lower = host.lowercase()
            // Known private hostnames: localhost and private tunnel/mesh domains.
            if (lower == "localhost" || lower.endsWith(".trycloudflare.com") ||
                lower.endsWith(".ts.net") || lower.endsWith(".netbird.cloud")
            ) return true
            // Exactly 4 dot-labels, and every label must parse as an int in 0..255.
            // mapNotNull would silently drop non-numeric labels, so "10.0.0.1.evil.com"
            // collapses to [10, 0, 0, 1] and looks like a private IP — that is the lookalike
            // subnet bug this check closes.
            val parts = lower.split('.')
            if (parts.size != 4) return false
            val nums = parts.mapNotNull { it.toIntOrNull() }
            if (nums.size != 4) return false
            if (nums.any { it !in 0..255 }) return false
            val a = nums[0]
            val b = nums[1]
            return a == 10 || (a == 172 && b in 16..31) || (a == 192 && b == 168) || a == 127 ||
                (a == 100 && b in 64..127)
        }
    }

    suspend fun historySamples(start: Long) = history.history(start, pcId)
}
