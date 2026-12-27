package com.Obscrum.pchwmonitor

import android.app.Application
import android.content.Context
import android.graphics.Bitmap
import android.net.Uri
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.preferencesDataStore
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.ProcessLifecycleOwner
import androidx.lifecycle.viewModelScope
import com.Obscrum.pchwmonitor.data.AppSettings
import com.Obscrum.pchwmonitor.data.AppError
import com.Obscrum.pchwmonitor.data.clearedActiveUiState
import com.Obscrum.pchwmonitor.data.ConnectionKey
import com.Obscrum.pchwmonitor.data.ConnectionPlan
import com.Obscrum.pchwmonitor.data.decideEnsureController
import com.Obscrum.pchwmonitor.data.EnsureControllerDecision
import com.Obscrum.pchwmonitor.data.isInsecureConnection
import com.Obscrum.pchwmonitor.data.requiresPlaintextConsent
import com.Obscrum.pchwmonitor.data.ServerConfig
import com.Obscrum.pchwmonitor.data.SettingsStore
import com.Obscrum.pchwmonitor.data.ThemeMode
import com.Obscrum.pchwmonitor.data.planConnections
import com.Obscrum.pchwmonitor.data.planOnStop
import com.Obscrum.pchwmonitor.data.resolveActiveServerId
import com.Obscrum.pchwmonitor.data.toConnectionKey
import com.Obscrum.pchwmonitor.data.local.HistoryDb
import com.Obscrum.pchwmonitor.data.local.HistoryRepository
import com.Obscrum.pchwmonitor.data.local.HistorySample
import com.Obscrum.pchwmonitor.data.network.ConnectionState
import com.Obscrum.pchwmonitor.data.network.DiscoveryService
import com.Obscrum.pchwmonitor.data.network.StatusParser
import com.Obscrum.pchwmonitor.data.network.WebSocketClient
import com.Obscrum.pchwmonitor.domain.model.SystemStatus
import com.Obscrum.pchwmonitor.service.MonitorNotificationService
import com.Obscrum.pchwmonitor.ui.dashboard.DashboardLayout
import com.Obscrum.pchwmonitor.ui.theme.CustomBackgroundManager
import com.Obscrum.pchwmonitor.util.QrMatch
import com.Obscrum.pchwmonitor.util.QrPayload
import com.Obscrum.pchwmonitor.util.matchServer
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

private val Context.settingsDataStore: DataStore<Preferences> by preferencesDataStore(name = "settings")

data class SetupInfoState(val setupInfoShown: Boolean, val serverCount: Int)

data class PendingPlaintextConsent(val serverId: String, val cfg: ServerConfig)

class MonitorViewModel(private val app: Application) : AndroidViewModel(app) {

    val settingsStore: SettingsStore = SettingsStore(app.settingsDataStore)
    val settings: StateFlow<AppSettings> = settingsStore.settings
        .stateIn(viewModelScope, SharingStarted.Eagerly, AppSettings())
    val setupInfoState: StateFlow<SetupInfoState?> = settingsStore.settings
        .map { SetupInfoState(it.setupInfoShown, it.servers.size) }
        .stateIn(viewModelScope, SharingStarted.Eagerly, null)
    val chartWindowSeconds: StateFlow<Int> = settingsStore.settings
        .map { it.chartWindowSeconds }
        .stateIn(viewModelScope, SharingStarted.Eagerly, AppSettings().chartWindowSeconds)
    val themePaletteId: StateFlow<String> = settingsStore.settings
        .map { it.themePaletteId }
        .stateIn(viewModelScope, SharingStarted.Eagerly, AppSettings().themePaletteId)
    val dashboardLayout: StateFlow<DashboardLayout> = settingsStore.settings
        .map { it.dashboardLayout }
        .stateIn(viewModelScope, SharingStarted.Eagerly, AppSettings().dashboardLayout)
    val servers: StateFlow<List<ServerConfig>> = settingsStore.settings
        .map { it.servers }
        .stateIn(viewModelScope, SharingStarted.Eagerly, emptyList())

    // Custom Background state
    private val _customBackgroundBitmap = MutableStateFlow<Bitmap?>(null)
    val customBackgroundBitmap: StateFlow<Bitmap?> = _customBackgroundBitmap.asStateFlow()

    val glassmorphism: StateFlow<Boolean> = settingsStore.settings
        .map { it.glassmorphismEnabled }
        .stateIn(viewModelScope, SharingStarted.Eagerly, false)

    // Cert trust dialog state
    private val _pendingCertHash = MutableStateFlow<String?>(null)
    val pendingCertHash: StateFlow<String?> = _pendingCertHash.asStateFlow()

    // Plaintext consent dialog state
    private val _pendingPlaintextConsent = MutableStateFlow<PendingPlaintextConsent?>(null)
    val pendingPlaintextConsent: StateFlow<PendingPlaintextConsent?> = _pendingPlaintextConsent.asStateFlow()

    // Insecure-connection banner state (reflects live connection state, not cleared on connect success)
    private val _insecureConnection = MutableStateFlow(false)
    val insecureConnection: StateFlow<Boolean> = _insecureConnection.asStateFlow()

    // Track collect jobs to cancel on server switch
    private val activeCollectJobs = mutableListOf<Job>()

    // Servers still waiting for a plaintext consent answer; the dialog shows one at a time.
    // Must stay above init: applyPlan can run while the constructor is still executing.
    private val consentQueue = LinkedHashMap<String, ServerConfig>()

    // Multi-PC state
    private val _controllers = mutableMapOf<String, MonitorController>()
    private val controllerPins = mutableMapOf<String, String?>()
    private val connectedConfigs = mutableMapOf<String, ServerConfig>()
    private val _activeServerId = MutableStateFlow<String?>(null)
    val activeServerId: StateFlow<String?> = _activeServerId.asStateFlow()

    private val _activeStatus = MutableStateFlow<SystemStatus?>(null)
    val activeStatus: StateFlow<SystemStatus?> = _activeStatus.asStateFlow()

    private val _activeConnection = MutableStateFlow<ConnectionState?>(ConnectionState.DISCONNECTED)
    val activeConnection: StateFlow<ConnectionState?> = _activeConnection.asStateFlow()

    private val _lastError = MutableStateFlow<AppError?>(null)
    val lastError: StateFlow<AppError?> = _lastError.asStateFlow()

    val discovery = DiscoveryService(viewModelScope, app)

    // Kept in a field so onCleared() can remove it from ProcessLifecycleOwner (BULGU-35).
    private val lifecycleHandler = BackgroundConnectionHandler(
        onForeground = {
            applyPlan(
                planConnections(
                    servers = settings.value.servers,
                    activeId = _activeServerId.value,
                    backgroundAll = settings.value.backgroundConnectAll,
                    current = connectedConfigs,
                ),
            )
        },
        onBackground = {
            applyPlan(planOnStop(connectedConfigs, settings.value.backgroundConnectAll))
        },
    )

    init {
        viewModelScope.launch {
            settings.map { it.toConnectionKey() }.distinctUntilChanged().collect { key ->
                applyPlan(
                    planConnections(
                        servers = key.servers,
                        activeId = key.activeServerId,
                        backgroundAll = key.backgroundConnectAll,
                        current = connectedConfigs,
                    ),
                )
                repairActive(key)
            }
        }
        viewModelScope.launch {
            settings.map { it.customBackgroundEnabled to it.customBackgroundUri }
                .distinctUntilChanged()
                .collect { (enabled, uri) ->
                    // Only reload the background when the (enabled, uri) pair actually changes;
                    // unrelated settings changes no longer trigger a decode.
                    if (enabled && uri != null) {
                        loadCustomBackground()
                    }
                }
        }
        viewModelScope.launch {
            settings.map { it.backgroundConnectAll }
                .distinctUntilChanged()
                .collect { enabled ->
                    if (enabled) {
                        runCatching { MonitorNotificationService.start(app) }
                    } else {
                        MonitorNotificationService.stop(app)
                    }
                }
        }
        ProcessLifecycleOwner.get().lifecycle.addObserver(lifecycleHandler)
    }

    private fun publishNextConsent() {
        _pendingPlaintextConsent.value =
            consentQueue.entries.firstOrNull()?.let { PendingPlaintextConsent(it.key, it.value) }
    }

    private fun applyPlan(plan: ConnectionPlan) {
        (plan.dispose + plan.disconnect).forEach { consentQueue.remove(it) }
        plan.dispose.forEach { id ->
            _controllers.remove(id)?.dispose()
            connectedConfigs.remove(id)
        }
        plan.disconnect.forEach { id ->
            _controllers[id]?.disconnect()
            connectedConfigs.remove(id)
        }
        plan.connect.forEach { (id, cfg) ->
            if (requiresPlaintextConsent(cfg)) {
                consentQueue[id] = cfg
                return@forEach
            }
            consentQueue.remove(id)
            ensureController(id, cfg).connect(
                cfg.ip,
                cfg.port,
                cfg.token,
                cfg.useTls,
                cfg.hostname,
            )
            connectedConfigs[id] = cfg
        }
        publishNextConsent()
    }

    private fun ensureController(id: String, cfg: ServerConfig): MonitorController {
        // The cert pin is baked into the WebSocketClient at construction; a changed pin
        // requires a fresh controller (BULGU-33).
        val decision = decideEnsureController(
            controllerPresent = id in _controllers,
            existingPin = controllerPins[id],
            newPin = cfg.trustedCertHash,
        )
        if (decision is EnsureControllerDecision.Replace) {
            _controllers.remove(id)?.dispose()
            controllerPins.remove(id)
        }
        return _controllers.getOrPut(id) {
            controllerPins[id] = cfg.trustedCertHash
            val client = WebSocketClient(parser = StatusParser, trustedCertHash = cfg.trustedCertHash)
            val hist = HistoryRepository(HistoryDb.get(getApplication()).historyDao())
            MonitorController(client = client, history = hist, scope = viewModelScope, pcId = id)
                .also { it.start() }
        }
    }

    private fun repairActive(key: ConnectionKey) {
        // key.activeServerId (persisted settings) is the single source of truth; a stale
        // _activeServerId is never preferred just because its server is still listed.
        val activeId = resolveActiveServerId(_activeServerId.value, key)
        _activeServerId.value = activeId
        val serverName = key.servers.find { it.id == activeId }?.name
        MonitorNotificationService.updateServerName(serverName)
        collectFromActiveController()
    }

    private fun collectFromActiveController() {
        activeCollectJobs.forEach { it.cancel() }
        activeCollectJobs.clear()
        // Reset visible state before (re)collecting so a previous PC's values never linger
        // (BULGU-33). Same-PC emissions (e.g. a token update) re-populate from the live
        // controller below — StateFlows emit their current value synchronously on collect —
        // so there is no user-visible flicker for the same active PC.
        val reset = clearedActiveUiState()
        _activeStatus.value = reset.status
        _activeConnection.value = reset.connection
        _lastError.value = reset.lastError
        _pendingCertHash.value = reset.pendingCertHash
        _insecureConnection.value = reset.insecureConnection
        val activeId = _activeServerId.value ?: return
        val ctrl = _controllers[activeId] ?: return
        activeCollectJobs += viewModelScope.launch {
            ctrl.status.collect {
                _activeStatus.value = it
                MonitorNotificationService.updateStatus(it)
            }
        }
        activeCollectJobs += viewModelScope.launch {
            ctrl.connection.collect {
                _activeConnection.value = it
                it?.let { state ->
                    MonitorNotificationService.updateConnectionState(state)
                    _insecureConnection.value = isInsecureConnection(state, connectedConfigs[activeId])
                }
            }
        }
        activeCollectJobs += viewModelScope.launch { ctrl.lastError.collect { _lastError.value = it } }
        activeCollectJobs += viewModelScope.launch {
            ctrl.certHash.collect { hash ->
                if (hash != null) _pendingCertHash.value = hash
            }
        }
    }

    fun setActiveServer(id: String) {
        // Settings write only: the settings flow collector reconciles via repairActive(), which
        // trusts key.activeServerId as the single source of truth and switches the active
        // controller / UI.
        viewModelScope.launch { settingsStore.setActiveServerId(id) }
    }

    fun addServer(server: ServerConfig) {
        viewModelScope.launch {
            settingsStore.addServer(server).onFailure { _lastError.value = AppError.AddressInvalid }
        }
    }

    fun removeServer(id: String) {
        _controllers.remove(id)?.dispose()
        connectedConfigs.remove(id)
        viewModelScope.launch { settingsStore.removeServer(id) }
    }

    fun connectViaQr(payload: QrPayload.Result) {
        when (val match = matchServer(settings.value.servers, payload)) {
            is QrMatch.Existing -> {
                // Persist the QR token and mark the server active so a re-scan of a known server
                // (same ip:port, new token) updates the stored credential instead of being discarded.
                // A token change alters connSignature, so planConnections disconnects/reconnects
                // the active link with it. Both writes go to SettingsStore; the settings collector
                // then reconciles via repairActive(), which trusts key.activeServerId as the single
                // source of truth and switches the active controller / UI.
                viewModelScope.launch { persistQrReconnect(settingsStore, match.serverId, payload.token) }
                setActiveServer(match.serverId)
            }
            is QrMatch.New -> addServer(match.config)
        }
    }

    fun trustCert(certHash: String) {
        val activeId = _activeServerId.value ?: return
        _pendingCertHash.value = null
        // Persisting the pin changes the server's connSignature, so the settings collector
        // reconciles via applyPlan -> ensureController, which recreates the controller when
        // the pin changed (BULGU-33). No connect logic is duplicated here.
        viewModelScope.launch { settingsStore.updateServerCertHash(activeId, certHash) }
    }

    fun confirmPlaintextConsent() {
        val pending = _pendingPlaintextConsent.value ?: return
        consentQueue.remove(pending.serverId)
        publishNextConsent()
        viewModelScope.launch {
            settingsStore.grantPlaintextConsent(pending.serverId)
            ensureController(pending.serverId, pending.cfg).connect(
                pending.cfg.ip, pending.cfg.port, pending.cfg.token, pending.cfg.useTls, pending.cfg.hostname,
            )
            connectedConfigs[pending.serverId] = pending.cfg
            if (pending.serverId == _activeServerId.value) {
                collectFromActiveController()
            }
        }
    }

    fun dismissPlaintextConsent() {
        _pendingPlaintextConsent.value?.let { consentQueue.remove(it.serverId) }
        publishNextConsent()
    }

    fun dismissCertDialog() {
        _pendingCertHash.value = null
    }

    suspend fun historySamples(start: Long): List<HistorySample> {
        val activeId = _activeServerId.value ?: return emptyList()
        return _controllers[activeId]?.historySamples(start) ?: emptyList()
    }

    fun setTheme(theme: ThemeMode) {
        viewModelScope.launch { settingsStore.setTheme(theme) }
    }

    fun setLanguage(language: String?) {
        viewModelScope.launch { settingsStore.setLanguage(language) }
    }

    fun markSetupInfoShown() {
        viewModelScope.launch { settingsStore.setSetupInfoShown(true) }
    }

    fun setChartWindowSeconds(seconds: Int) {
        viewModelScope.launch { settingsStore.setChartWindowSeconds(seconds) }
    }

    fun setThemePalette(id: String) {
        viewModelScope.launch { settingsStore.setThemePalette(id) }
    }

    fun setBackgroundConnectAll(enabled: Boolean) {
        viewModelScope.launch { settingsStore.setBackgroundConnectAll(enabled) }
    }

    fun setDashboardLayout(layout: DashboardLayout) {
        viewModelScope.launch { settingsStore.setDashboardLayout(layout) }
    }

    // Custom Background methods
    fun setCustomBackgroundEnabled(enabled: Boolean) {
        viewModelScope.launch {
            settingsStore.setCustomBackgroundEnabled(enabled)
            if (enabled) {
                loadCustomBackground()
            } else {
                _customBackgroundBitmap.value = null
            }
        }
    }

    fun setGlassmorphismEnabled(enabled: Boolean) {
        viewModelScope.launch { settingsStore.setGlassmorphismEnabled(enabled) }
    }

    fun pickCustomBackground(uriString: String) {
        viewModelScope.launch {
            val uri = Uri.parse(uriString)
            val context = getApplication<Application>()
            val saved = CustomBackgroundManager.saveBackground(context, uri)
            if (saved) {
                settingsStore.setCustomBackgroundUri(uriString)
                loadCustomBackground()
            }
        }
    }

    fun removeCustomBackground() {
        viewModelScope.launch {
            val context = getApplication<Application>()
            CustomBackgroundManager.removeBackground(context)
            settingsStore.setCustomBackgroundUri(null)
            _customBackgroundBitmap.value = null
        }
    }

    private fun loadCustomBackground() {
        viewModelScope.launch {
            val context = getApplication<Application>()
            val bitmap = CustomBackgroundManager.loadBitmap(context)
            _customBackgroundBitmap.value = bitmap
        }
    }

    override fun onCleared() {
        ProcessLifecycleOwner.get().lifecycle.removeObserver(lifecycleHandler)
        _controllers.values.forEach { it.dispose() }
        _controllers.clear()
        controllerPins.clear()
        connectedConfigs.clear()
    }
}

/**
 * Persistence seam for a QR re-scan of an already-known server: replaces the stored token with the
 * QR's token and marks the server active. No ViewModel/Android dependencies, so it can be covered
 * by a plain JVM SettingsStore test (no Robolectric needed).
 */
suspend fun persistQrReconnect(store: SettingsStore, serverId: String, token: String) {
    store.updateServerToken(serverId, token)
    store.setActiveServerId(serverId)
}
