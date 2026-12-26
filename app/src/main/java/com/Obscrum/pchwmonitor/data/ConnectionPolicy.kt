package com.Obscrum.pchwmonitor.data

import com.Obscrum.pchwmonitor.data.network.ConnectionState

data class ConnectionKey(
    val servers: List<ServerConfig>,
    val activeServerId: String?,
    val backgroundConnectAll: Boolean,
)

fun AppSettings.toConnectionKey(): ConnectionKey =
    ConnectionKey(
        servers = servers,
        activeServerId = activeServerId,
        backgroundConnectAll = backgroundConnectAll,
    )

data class ConnectionPlan(
    val connect: Map<String, ServerConfig>,
    val disconnect: Set<String>,
    val dispose: Set<String>,
)

private fun ServerConfig.connSignature(): List<Any?> =
    listOf(ip, port, token, hostname, useTls, trustedCertHash)

fun planConnections(
    servers: List<ServerConfig>,
    activeId: String?,
    backgroundAll: Boolean,
    current: Map<String, ServerConfig>,
): ConnectionPlan {
    val serverIds = servers.map { it.id }.toSet()
    val desired: Set<String> = if (backgroundAll) {
        serverIds
    } else {
        activeId?.let { setOf(it) } ?: emptySet()
    }
    val desiredById = servers.associateBy { it.id }

    val dispose = current.keys - serverIds

    val disconnect = buildSet {
        for (id in current.keys) {
            if (id in dispose) continue
            if (id !in desired) {
                add(id)
            } else {
                val wanted = desiredById.getValue(id)
                if (current.getValue(id).connSignature() != wanted.connSignature()) {
                    add(id)
                }
            }
        }
    }

    val connect = desired.mapNotNull { id ->
        val wanted = desiredById[id] ?: return@mapNotNull null
        val now = current[id]
        if (now == null || now.connSignature() != wanted.connSignature()) id to wanted else null
    }.toMap()

    return ConnectionPlan(connect = connect, disconnect = disconnect, dispose = dispose)
}

fun planOnStop(current: Map<String, ServerConfig>, backgroundAll: Boolean): ConnectionPlan =
    if (backgroundAll) {
        ConnectionPlan(connect = emptyMap(), disconnect = emptySet(), dispose = emptySet())
    } else {
        // Snapshot the keys: the returned plan must not change if `current` is mutated later
        // (a live `current.keys` view caused a ConcurrentModificationException in applyPlan).
        ConnectionPlan(connect = emptyMap(), disconnect = current.keys.toSet(), dispose = emptySet())
    }

/** Resolves the active server id for a settings snapshot. `key.activeServerId` (persisted
 * settings) is the single source of truth; a stale in-memory id is never preferred just because
 * its server is still listed. `currentInMemory` is the VM's cached id and is deliberately ignored,
 * so the settings flow collector drives `_activeServerId` via `repairActive`. */
fun resolveActiveServerId(_currentInMemory: String?, key: ConnectionKey): String? = key.activeServerId

fun requiresPlaintextConsent(cfg: ServerConfig, consentGranted: Boolean): Boolean =
    !cfg.useTls && cfg.token != null && !consentGranted

fun isInsecureConnection(state: ConnectionState, cfg: ServerConfig?): Boolean =
    state == ConnectionState.CONNECTED && cfg?.useTls == false
