package com.Obscrum.pchwmonitor.data

import com.Obscrum.pchwmonitor.data.network.ConnectionState
import com.Obscrum.pchwmonitor.domain.model.SystemStatus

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

/** Whether `cfg` needs a fresh plaintext consent before it may connect.
 * Consent is stored per-server row (ServerConfig.plaintextConsent), so a grant for one
 * server never satisfies another. Consent gates whether connect is ALLOWED, not connection
 * params, so it deliberately stays out of `connSignature` (no grant → reconnect churn). */
fun requiresPlaintextConsent(cfg: ServerConfig): Boolean =
    !cfg.useTls && cfg.token != null && !cfg.plaintextConsent

fun isInsecureConnection(state: ConnectionState, cfg: ServerConfig?): Boolean =
    state == ConnectionState.CONNECTED && cfg?.useTls == false

/**
 * The state the active-PC UI is reset to before (re)collecting from the live controller.
 * A previous PC's status/connection/error must never linger after a switch (BULGU-33).
 * Same-PC emissions re-populate from the live controller (StateFlows emit their current
 * value synchronously on collect), so there is no visible flicker for the same active PC.
 */
data class ActiveUiState(
    val status: SystemStatus?,
    val connection: ConnectionState,
    val lastError: AppError?,
    val pendingCertHash: String?,
    val insecureConnection: Boolean,
)

fun clearedActiveUiState(): ActiveUiState =
    ActiveUiState(null, ConnectionState.DISCONNECTED, null, null, false)

/** Whether a cert-pin change forces the controller to be disposed and recreated.
 * The pin is baked into the WebSocketClient at construction, so any pin change requires
 * a new controller; null-to-null is not a change (BULGU-33). */
fun pinChanged(currentPin: String?, newPin: String?): Boolean = currentPin != newPin

/**
 * The decision `ensureController` must make for a controller, given the live-controller state
 * (whether a controller already exists for `id` and its recorded pin) and the desired pin.
 * The cert pin is baked into the WebSocketClient at construction, so any pin change forces
 * disposal + recreation; a missing controller always forces creation (BULGU-33).
 */
sealed interface EnsureControllerDecision {
    object ReuseExisting : EnsureControllerDecision
    data class Replace(val pin: String?) : EnsureControllerDecision
}

fun decideEnsureController(
    controllerPresent: Boolean,
    existingPin: String?,
    newPin: String?,
): EnsureControllerDecision =
    when {
        !controllerPresent -> EnsureControllerDecision.Replace(newPin)
        pinChanged(existingPin, newPin) -> EnsureControllerDecision.Replace(newPin)
        else -> EnsureControllerDecision.ReuseExisting
    }
