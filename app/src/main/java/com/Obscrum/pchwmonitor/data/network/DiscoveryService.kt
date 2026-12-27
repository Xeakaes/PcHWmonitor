package com.Obscrum.pchwmonitor.data.network

import android.content.Context
import android.net.wifi.WifiManager
import android.util.Log
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.nio.charset.StandardCharsets

class DiscoveryService(
    private val scope: CoroutineScope,
    private val context: Context? = null,
) {
    companion object {
        private const val TAG = "DiscoveryService"
        private const val BROADCAST_PORT = 8766
        private const val MAGIC = "PCHW"
        private const val BUFFER_SIZE = 1024
        internal const val MAX_SERVERS = 32

        private val discoveryJson = Json { ignoreUnknownKeys = true }

        @Serializable
        private data class DiscoveryPacket(
            val magic: String? = null,
            val name: String? = null,
            val port: Int? = null,
            val version: String? = null,
        )

        internal fun parseDiscoveryPacket(
            data: ByteArray,
            length: Int,
            senderIp: String?,
            port: Int,
        ): DiscoveredServer? {
            val packet = try {
                discoveryJson.decodeFromString<DiscoveryPacket>(String(data, 0, length, StandardCharsets.UTF_8))
            } catch (e: Exception) {
                return null // malformed JSON: the caller continues to the next packet
            }
            if (packet.magic != MAGIC) return null
            return DiscoveredServer(
                name = packet.name ?: "",
                ip = senderIp ?: "",
                port = packet.port ?: port,
                version = packet.version ?: "unknown",
            )
        }

        internal fun shouldAcceptDiscovered(
            existing: Collection<DiscoveredServer>,
            candidate: DiscoveredServer,
        ): Boolean {
            return existing.size < MAX_SERVERS && existing.none { it.ip == candidate.ip && it.port == candidate.port }
        }
    }

    data class DiscoveredServer(
        val name: String,
        val ip: String,
        val port: Int,
        val version: String,
    )

    private val _servers = MutableStateFlow<List<DiscoveredServer>>(emptyList())
    val servers: StateFlow<List<DiscoveredServer>> = _servers.asStateFlow()

    private val _isScanning = MutableStateFlow(false)
    val isScanning: StateFlow<Boolean> = _isScanning.asStateFlow()

    private var scanJob: Job? = null

    fun startScan(timeoutMs: Long = 5000L) {
        // Claim the flag before launching so two quick calls cannot both start a scan.
        if (!_isScanning.compareAndSet(false, true)) return

        scanJob = scope.launch(Dispatchers.IO) {
            _servers.value = emptyList()

            val discovered = mutableListOf<DiscoveredServer>()
            var socket: DatagramSocket? = null
            var multicastLock: WifiManager.MulticastLock? = null

            try {
                context?.let { ctx ->
                    val wifiManager = ctx.applicationContext.getSystemService(Context.WIFI_SERVICE) as? WifiManager
                    wifiManager?.let {
                        multicastLock = it.createMulticastLock("pchw_discovery").apply {
                            setReferenceCounted(true)
                            acquire()
                        }
                    }
                }

                socket = DatagramSocket(BROADCAST_PORT)
                socket.broadcast = true
                socket.soTimeout = timeoutMs.toInt()

                val buffer = ByteArray(BUFFER_SIZE)
                val packet = DatagramPacket(buffer, buffer.size)
                val startTime = System.currentTimeMillis()

                while (System.currentTimeMillis() - startTime < timeoutMs) {
                    try {
                        socket.receive(packet)
                        val senderIp = packet.address?.hostAddress
                        val server = parseDiscoveryPacket(packet.data, packet.length, senderIp, 8765) ?: continue
                        if (shouldAcceptDiscovered(discovered, server)) {
                            discovered.add(server)
                            _servers.value = discovered.toList()
                            Log.d(TAG, "Discovered server: ${server.name} at ${server.ip}:${server.port}")
                        }
                    } catch (e: java.net.SocketTimeoutException) {
                        break
                    }
                }
            } catch (e: Exception) {
                Log.e(TAG, "Discovery scan failed", e)
            } finally {
                socket?.close()
                multicastLock?.release()
                _isScanning.value = false
                Log.d(TAG, "Discovery scan complete, found ${discovered.size} servers")
            }
        }
    }

    fun stopScan() {
        scanJob?.cancel()
        _isScanning.value = false
    }
}
