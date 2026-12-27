package com.Obscrum.pchwmonitor.ui.servers

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.Obscrum.pchwmonitor.data.AppSettings
import com.Obscrum.pchwmonitor.data.FieldIssue
import com.Obscrum.pchwmonitor.data.IssueCode
import com.Obscrum.pchwmonitor.data.IssueSeverity
import com.Obscrum.pchwmonitor.data.ServerConfig
import com.Obscrum.pchwmonitor.data.ServerField
import com.Obscrum.pchwmonitor.data.ServerValidator
import com.Obscrum.pchwmonitor.data.SettingsStore
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import java.util.UUID

class ServerEditViewModel(
    private val store: SettingsStore,
    private val serverId: String?,
) : ViewModel() {

    val name = MutableStateFlow("")
    val ip = MutableStateFlow("")
    val port = MutableStateFlow("")
    val token = MutableStateFlow("")
    val hostname = MutableStateFlow("")
    val useTls = MutableStateFlow(false)

    private val _issues = MutableStateFlow<List<FieldIssue>>(emptyList())
    val issues: StateFlow<List<FieldIssue>> = _issues.asStateFlow()

    private val _isSaving = MutableStateFlow(false)
    val isSaving: StateFlow<Boolean> = _isSaving.asStateFlow()

    private val _saveFailed = MutableStateFlow(false)
    val saveFailed: StateFlow<Boolean> = _saveFailed.asStateFlow()

    val isNew: Boolean = serverId == null

    private var prefilled = false

    init {
        viewModelScope.launch {
            store.settings.collect { settings ->
                if (prefilled) return@collect
                prefill(settings)
            }
        }
    }

    private fun prefill(settings: AppSettings) {
        prefilled = true
        if (isNew) {
            port.value = "8765"
            return
        }
        settings.servers.find { it.id == serverId }?.let { row ->
            name.value = row.name
            ip.value = row.ip
            port.value = row.port.toString()
            token.value = row.token.orEmpty()
            hostname.value = row.hostname.orEmpty()
            useTls.value = row.useTls
        }
    }

    suspend fun save(defaultName: String = ""): Boolean {
        if (_isSaving.value) return false
        _isSaving.value = true
        try {
            _saveFailed.value = false
            val portNumber = port.value.toIntOrNull()
            val effectiveName = name.value.trim().ifBlank { defaultName }
            val trimmedIp = ip.value.trim()
            val trimmedToken = token.value.trim()
            val cleanHostname = ServerValidator.normalizeHostname(hostname.value)
            if (cleanHostname == null) {
                _issues.value = listOf(
                    FieldIssue(ServerField.IP, IssueCode.INVALID_HOSTNAME, IssueSeverity.ERROR),
                )
                return false
            }
            val storedHostname = cleanHostname.ifBlank { null }
            // A plaintext server needs a hostname; TLS with no hostname (IP-only) is valid.
            val tls = useTls.value || cleanHostname.isNotEmpty()
            val validated = ServerValidator.validate(
                ip = trimmedIp,
                port = portNumber,
                name = effectiveName,
                hostname = storedHostname,
                existingNames = store.settings.first().servers
                    .filter { it.id != serverId }
                    .map { it.name },
            )
            _issues.value = validated
            if (validated.any { it.severity == IssueSeverity.ERROR }) return false
            val portNumberOrBlocked = portNumber ?: return false
            val result = if (isNew) {
                store.addServer(
                    ServerConfig(
                        id = UUID.randomUUID().toString(),
                        name = effectiveName,
                        ip = trimmedIp,
                        port = portNumberOrBlocked,
                        token = trimmedToken.ifBlank { null },
                        hostname = storedHostname,
                        useTls = tls,
                    ),
                )
            } else {
                store.updateServerConnection(
                    id = serverId!!,
                    name = effectiveName,
                    ip = trimmedIp,
                    port = portNumberOrBlocked,
                    token = trimmedToken.ifBlank { null },
                    hostname = storedHostname,
                    useTls = tls,
                )
            }
            if (result.isSuccess) {
                name.value = effectiveName
                _saveFailed.value = false
                return true
            }
            _saveFailed.value = true
            return false
        } finally {
            _isSaving.value = false
        }
    }

    companion object {
        fun factory(store: SettingsStore, serverId: String?): ViewModelProvider.Factory =
            object : ViewModelProvider.Factory {
                override fun <T : ViewModel> create(modelClass: Class<T>): T {
                    @Suppress("UNCHECKED_CAST")
                    return ServerEditViewModel(store, serverId) as T
                }
            }
    }
}
