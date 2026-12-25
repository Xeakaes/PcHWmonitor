package com.Obscrum.pchwmonitor.ui.navigation

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowDropUp
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.ShowChart
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.ScrollableTabRow
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.navigation.NavDestination.Companion.hierarchy
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import android.os.Build
import androidx.lifecycle.viewmodel.compose.viewModel
import com.Obscrum.pchwmonitor.MonitorViewModel
import com.Obscrum.pchwmonitor.R
import com.Obscrum.pchwmonitor.data.SetupInfo
import com.Obscrum.pchwmonitor.data.network.ConnectionState
import com.Obscrum.pchwmonitor.ui.components.EmptyStateCta
import com.Obscrum.pchwmonitor.ui.dashboard.DashboardScreen
import com.Obscrum.pchwmonitor.ui.servers.ServerEditScreen
import com.Obscrum.pchwmonitor.ui.servers.ServerEditViewModel
import com.Obscrum.pchwmonitor.ui.servers.ServerSetupInfoDialog
import com.Obscrum.pchwmonitor.ui.servers.ServersScreen
import com.Obscrum.pchwmonitor.ui.theme.PaletteDefinitions
import com.Obscrum.pchwmonitor.ui.history.HistoryMetric
import com.Obscrum.pchwmonitor.ui.history.HistoryScreen
import com.Obscrum.pchwmonitor.ui.settings.SettingsScreen
import com.Obscrum.pchwmonitor.ui.RequestRuntimePermissions
import com.Obscrum.pchwmonitor.ui.resolveError

private data class NavItem(
    val route: String,
    val labelRes: Int,
    val icon: ImageVector,
)

private val items = listOf(
    NavItem("dashboard", R.string.tab_dashboard, Icons.Filled.Home),
    NavItem("history", R.string.tab_history, Icons.Filled.ShowChart),
    NavItem("settings", R.string.tab_settings, Icons.Filled.Settings),
)

@Composable
fun AppNavHost(viewModel: MonitorViewModel, modifier: Modifier = Modifier) {
    val navController = rememberNavController()
    val status by viewModel.activeStatus.collectAsState()
    val connection by viewModel.activeConnection.collectAsState()
    val chartWindowSeconds by viewModel.chartWindowSeconds.collectAsState()
    val dashboardLayout by viewModel.dashboardLayout.collectAsState()
    val windowSize = LocalWindowInfo.current.containerSize
    val landscape = windowSize.width >= windowSize.height
    var navHidden by rememberSaveable { mutableStateOf(false) }
    LaunchedEffect(landscape) {
        if (landscape) navHidden = true
    }

    val settings by viewModel.settings.collectAsState()
    RequestRuntimePermissions(notificationsNeeded = settings.backgroundConnectAll)

    Box(modifier = Modifier.fillMaxSize()) {
        Scaffold(
            modifier = modifier,
            bottomBar = {
                if (!landscape || !navHidden) {
                    NavigationBar {
                        val backStackEntry by navController.currentBackStackEntryAsState()
                        val currentDestination = backStackEntry?.destination
                        items.forEach { item ->
                            NavigationBarItem(
                                selected = currentDestination?.hierarchy?.any { it.route == item.route } == true,
                                onClick = {
                                    navController.navigate(item.route) {
                                        popUpTo(navController.graph.findStartDestination().id) {
                                            saveState = true
                                        }
                                        launchSingleTop = true
                                        restoreState = true
                                    }
                                },
                                icon = { Icon(item.icon, contentDescription = null) },
                                label = { Text(stringResource(item.labelRes)) },
                            )
                        }
                    }
                }
            },
        ) { innerPadding ->
            NavHost(
                navController = navController,
                startDestination = "dashboard",
                modifier = Modifier.padding(innerPadding),
            ) {
                composable("dashboard") {
                    var editMode by rememberSaveable { mutableStateOf(false) }
                    val customBackgroundBitmap by viewModel.customBackgroundBitmap.collectAsState()
                    val glassmorphism by viewModel.glassmorphism.collectAsState()
                    val activeStatus by viewModel.activeStatus.collectAsState()
                    val activeConnection by viewModel.activeConnection.collectAsState()
                    val activeServerId by viewModel.activeServerId.collectAsState()
                    val servers by viewModel.servers.collectAsState()
                    Column(modifier = Modifier.fillMaxSize()) {
                        if (servers.isEmpty()) {
                            Box(
                                modifier = Modifier.fillMaxSize(),
                                contentAlignment = Alignment.Center,
                            ) {
                                EmptyStateCta(
                                    title = stringResource(R.string.servers_empty_title),
                                    description = stringResource(R.string.dashboard_empty_desc),
                                    actionLabel = stringResource(R.string.dashboard_empty_action),
                                    onAction = { navController.navigate("servers") },
                                )
                            }
                        } else {
                            val insecure by viewModel.insecureConnection.collectAsState()
                            if (insecure) {
                                Surface(color = MaterialTheme.colorScheme.errorContainer, modifier = Modifier.fillMaxWidth()) {
                                    Row(
                                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                                    ) {
                                        Icon(Icons.Filled.Warning, contentDescription = null, tint = MaterialTheme.colorScheme.onErrorContainer)
                                        Text(
                                            text = stringResource(R.string.banner_unencrypted),
                                            color = MaterialTheme.colorScheme.onErrorContainer,
                                            style = MaterialTheme.typography.bodySmall,
                                        )
                                    }
                                }
                            }
                            if (servers.size > 1) {
                                ScrollableTabRow(
                                    selectedTabIndex = servers.indexOfFirst { it.id == activeServerId }.coerceAtLeast(0),
                                    modifier = Modifier.fillMaxWidth(),
                                ) {
                                    servers.forEach { server ->
                                        Tab(
                                            selected = server.id == activeServerId,
                                            onClick = { viewModel.setActiveServer(server.id) },
                                            text = {
                                                Text(server.name.ifBlank { stringResource(R.string.default_server_name) })
                                            },
                                        )
                                    }
                                }
                            }
                            DashboardScreen(
                                status = activeStatus,
                                connection = activeConnection ?: ConnectionState.DISCONNECTED,
                                chartWindowSeconds = chartWindowSeconds,
                                layout = dashboardLayout,
                                onLayoutChange = viewModel::setDashboardLayout,
                                editMode = editMode,
                                onEditModeChange = { editMode = it },
                                labelMenuHide = stringResource(R.string.menu_hide),
                                labelMenuPin = stringResource(R.string.menu_pin),
                                labelMenuUnpin = stringResource(R.string.menu_unpin),
                                labelMenuEdit = stringResource(R.string.menu_edit_layout),
                                labelMenuFpsDetails = stringResource(R.string.fps_details_title),
                                labelEditDone = stringResource(R.string.edit_done),
                                labelEditCancel = stringResource(R.string.edit_cancel),
                                labelHiddenCards = stringResource(R.string.hidden_cards),
                                labelCardWidthHalf = stringResource(R.string.card_width_half),
                                labelCardWidthFull = stringResource(R.string.card_width_full),
                                labelConnecting = stringResource(R.string.connecting),
                                labelConnected = stringResource(R.string.connected),
                                labelDisconnected = stringResource(R.string.disconnected),
                                labelCpu = stringResource(R.string.cpu),
                                labelCpuTemp = stringResource(R.string.cpu_temp),
                                labelUsage = stringResource(R.string.usage),
                                labelClock = stringResource(R.string.core_clock),
                                labelPower = stringResource(R.string.power),
                                labelCores = stringResource(R.string.cores),
                                labelGpuTemp = stringResource(R.string.gpu_temp),
                                labelHotspot = stringResource(R.string.gpu_hotspot),
                                labelVram = stringResource(R.string.vram),
                                labelCoreClock = stringResource(R.string.core_clock),
                                labelMemClock = stringResource(R.string.mem_clock),
                                labelIntegratedGpu = stringResource(R.string.label_integrated_gpu),
                                labelRam = stringResource(R.string.ram),
                                labelRamUsed = stringResource(R.string.ram_used),
                                labelNoData = stringResource(R.string.no_data),
                                labelFps = stringResource(R.string.fps_card_title),
                                labelFpsAvg = stringResource(R.string.fps_avg),
                                labelFpsOnePercentLow = stringResource(R.string.fps_1pct_low),
                                labelFpsDetails = stringResource(R.string.fps_details_title),
                                labelFpsHint = stringResource(R.string.fps_hint),
                                labelDisk = stringResource(R.string.disk_card_title),
                                labelDiskRead = stringResource(R.string.disk_read),
                                labelDiskWrite = stringResource(R.string.disk_write),
                                labelDiskUsage = stringResource(R.string.disk_usage),
                                labelNet = stringResource(R.string.net_card_title),
                                labelNetDownload = stringResource(R.string.net_download),
                                labelNetUpload = stringResource(R.string.net_upload),
                                labelFan = stringResource(R.string.fan_card_title),
                                labelDefaultServerName = stringResource(R.string.default_server_name),
                                customBackgroundBitmap = customBackgroundBitmap,
                                glassmorphism = glassmorphism,
                            )
                        }
                    }
                }
                composable("history") {
                    HistoryScreen(
                        loadSamples = { start -> viewModel.historySamples(start) },
                        metricLabels = mapOf(
                            HistoryMetric.CPU_TEMP to stringResource(R.string.metric_cpu_temp),
                            HistoryMetric.CPU_USAGE to stringResource(R.string.metric_cpu_usage),
                            HistoryMetric.GPU_TEMP to stringResource(R.string.metric_gpu_temp),
                            HistoryMetric.GPU_USAGE to stringResource(R.string.metric_gpu_usage),
                            HistoryMetric.GPU_HOTSPOT to stringResource(R.string.metric_gpu_hotspot),
                            HistoryMetric.RAM_USAGE to stringResource(R.string.metric_ram_usage),
                        ),
                        labelLastHour = stringResource(R.string.last_hour),
                        labelMin = stringResource(R.string.min),
                        labelMax = stringResource(R.string.max),
                        labelNoData = stringResource(R.string.no_data),
                    )
                }
                composable("settings") {
                    val settings by viewModel.settings.collectAsState()
                    val glassmorphism by viewModel.glassmorphism.collectAsState()
                    val activeServerId by viewModel.activeServerId.collectAsState()
                    val servers by viewModel.servers.collectAsState()
                    SettingsScreen(
                        settings = settings,
                        connection = connection ?: ConnectionState.DISCONNECTED,
                        servers = servers,
                        activeServerId = activeServerId,
                        onManageServers = { navController.navigate("servers") },
                        backgroundConnectAll = settings.backgroundConnectAll,
                        onBackgroundConnectAllToggle = viewModel::setBackgroundConnectAll,
                        labelConnecting = stringResource(R.string.connecting),
                        labelConnected = stringResource(R.string.connected),
                        labelDisconnected = stringResource(R.string.disconnected),
                        labelTheme = stringResource(R.string.theme),
                        labelThemeSystem = stringResource(R.string.theme_system),
                        labelThemeLight = stringResource(R.string.theme_light),
                        labelThemeDark = stringResource(R.string.theme_dark),
                        labelThemePalette = stringResource(R.string.theme_palette),
                        paletteLabels = PaletteDefinitions.idsForApi(Build.VERSION.SDK_INT).map { id ->
                            val labelRes = when (id) {
                                "default" -> R.string.palette_default
                                "ocean" -> R.string.palette_ocean
                                "ember" -> R.string.palette_ember
                                "forest" -> R.string.palette_forest
                                "gold" -> R.string.palette_gold
                                "midnight" -> R.string.palette_midnight
                                "sunset" -> R.string.palette_sunset
                                "arctic" -> R.string.palette_arctic
                                "material_you" -> R.string.palette_material_you
                                else -> R.string.palette_default
                            }
                            id to stringResource(labelRes)
                        },
                        paletteId = settings.themePaletteId,
                        onPaletteChange = viewModel::setThemePalette,
                        onThemeChange = viewModel::setTheme,
                        labelLanguage = stringResource(R.string.settings_language),
                        labelLanguageSystem = stringResource(R.string.settings_language_system),
                        languages = listOf(
                            null to stringResource(R.string.settings_language_system),
                            "en" to stringResource(R.string.language_en),
                            "el" to stringResource(R.string.language_el),
                            "fr" to stringResource(R.string.language_fr),
                            "de" to stringResource(R.string.language_de),
                            "es" to stringResource(R.string.language_es),
                            "it" to stringResource(R.string.language_it),
                            "pt" to stringResource(R.string.language_pt),
                            "pt-BR" to stringResource(R.string.language_pt_br),
                            "ru" to stringResource(R.string.language_ru),
                            "tr" to stringResource(R.string.language_tr),
                            "pl" to stringResource(R.string.language_pl),
                            "nl" to stringResource(R.string.language_nl),
                            "zh" to stringResource(R.string.language_zh),
                            "zh-TW" to stringResource(R.string.language_zh_tw),
                            "ja" to stringResource(R.string.language_ja),
                        ),
                        onLanguageChange = viewModel::setLanguage,
                        labelChartWindow = stringResource(R.string.chart_window),
                        labelChartWindow30s = stringResource(R.string.chart_window_30s),
                        labelChartWindow60s = stringResource(R.string.chart_window_60s),
                        labelChartWindow300s = stringResource(R.string.chart_window_300s),
                        onChartWindowChange = viewModel::setChartWindowSeconds,
                        labelSupport = stringResource(R.string.support),
                        labelSupportDescription = stringResource(R.string.support_description),
                        labelSupportPatreon = stringResource(R.string.support_patreon),
                        labelSupportBuyMeACoffee = stringResource(R.string.support_buy_me_a_coffee),
                        // Custom Background parameters
                        labelCustomBackground = stringResource(R.string.custom_background),
                        labelCustomBackgroundDescription = stringResource(R.string.custom_background_description),
                        labelCustomBackgroundEnable = stringResource(R.string.custom_background_enable),
                        labelCustomBackgroundPick = stringResource(R.string.custom_background_pick),
                        labelCustomBackgroundRemove = stringResource(R.string.custom_background_remove),
                        labelCustomBackgroundBlur = stringResource(R.string.custom_background_blur),
                        labelCustomBackgroundBlurDescription = stringResource(R.string.custom_background_blur_description),
                        customBackgroundEnabled = settings.customBackgroundEnabled,
                        glassmorphism = glassmorphism,
                        customBackgroundUri = settings.customBackgroundUri,
                        onCustomBackgroundToggle = viewModel::setCustomBackgroundEnabled,
                        onGlassmorphismToggle = viewModel::setGlassmorphismEnabled,
                        onCustomBackgroundPick = viewModel::pickCustomBackground,
                        onCustomBackgroundRemove = viewModel::removeCustomBackground,
                    )
                }
                composable("servers") {
                    val servers by viewModel.servers.collectAsState()
                    val activeServerId by viewModel.activeServerId.collectAsState()
                    val activeConnection by viewModel.activeConnection.collectAsState()
                    val context = LocalContext.current
                    val errorMessage = viewModel.lastError.collectAsState().value?.let { context.resolveError(it) }
                    var setupHelpVisible by rememberSaveable { mutableStateOf(false) }
                    ServersScreen(
                        servers = servers,
                        activeServerId = activeServerId,
                        connectionState = activeConnection,
                        onBack = { navController.popBackStack() },
                        onSelect = viewModel::setActiveServer,
                        onEdit = { id -> navController.navigate("server_edit?serverId=$id") },
                        onDelete = viewModel::removeServer,
                        onQrPayload = viewModel::connectViaQr,
                        onAddManual = { navController.navigate("server_edit") },
                        errorMessage = errorMessage,
                        onShowSetupHelp = { setupHelpVisible = true },
                    )
                    if (setupHelpVisible) {
                        ServerSetupInfoDialog(
                            onDismiss = { setupHelpVisible = false },
                        )
                    }
                }
                composable(
                    route = "server_edit?serverId={serverId}",
                    arguments = listOf(
                        navArgument("serverId") {
                            type = NavType.StringType
                            nullable = true
                            defaultValue = null
                        },
                    ),
                ) { backStackEntry ->
                    val serverId = backStackEntry.arguments?.getString("serverId")
                    val editViewModel: ServerEditViewModel = viewModel(
                        factory = ServerEditViewModel.factory(viewModel.settingsStore, serverId),
                    )
                    val discoveredServers by viewModel.discovery.servers.collectAsState()
                    val isScanning by viewModel.discovery.isScanning.collectAsState()
                    ServerEditScreen(
                        viewModel = editViewModel,
                        onBack = { navController.popBackStack() },
                        onSaved = { navController.popBackStack() },
                        discoveredServers = discoveredServers.map { Triple(it.name, it.ip, it.port) },
                        isScanning = isScanning,
                        onDiscover = { viewModel.discovery.startScan() },
                    )
                }
            }
        }
        if (landscape && navHidden) {
            IconButton(
                onClick = { navHidden = false },
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .padding(bottom = 8.dp)
                    .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.6f), CircleShape),
            ) {
                Icon(
                    Icons.Filled.ArrowDropUp,
                    contentDescription = stringResource(R.string.nav_show),
                )
            }
        }
        // Cert trust dialog
        val pendingCertHash by viewModel.pendingCertHash.collectAsState()
        if (pendingCertHash != null) {
            AlertDialog(
                onDismissRequest = { viewModel.dismissCertDialog() },
                title = { Text(stringResource(R.string.cert_trust_title)) },
                text = {
                    Column {
                        Text(stringResource(R.string.cert_trust_message))
                        Spacer(modifier = Modifier.height(8.dp))
                        Text(
                            text = stringResource(R.string.cert_trust_sha, pendingCertHash ?: ""),
                            style = MaterialTheme.typography.bodySmall,
                        )
                        Spacer(modifier = Modifier.height(8.dp))
                        Text(stringResource(R.string.cert_trust_confirm_message))
                    }
                },
                confirmButton = {
                    Button(onClick = { pendingCertHash?.let { viewModel.trustCert(it) } }) {
                        Text(stringResource(R.string.cert_trust_action))
                    }
                },
                dismissButton = {
                    Button(onClick = { viewModel.dismissCertDialog() }) {
                        Text(stringResource(R.string.cert_trust_cancel))
                    }
                },
            )
        }
        // Plaintext consent dialog
        val pendingConsent by viewModel.pendingPlaintextConsent.collectAsState()
        if (pendingConsent != null) {
            AlertDialog(
                onDismissRequest = { viewModel.dismissPlaintextConsent() },
                title = { Text(stringResource(R.string.plaintext_consent_title)) },
                text = { Text(stringResource(R.string.plaintext_consent_message)) },
                confirmButton = {
                    Button(onClick = { viewModel.confirmPlaintextConsent() }) {
                        Text(stringResource(R.string.plaintext_consent_confirm))
                    }
                },
                dismissButton = {
                    Button(onClick = { viewModel.dismissPlaintextConsent() }) {
                        Text(stringResource(R.string.cert_trust_cancel))
                    }
                },
            )
        }
        // First-launch setup info dialog (gated on DataStore load via nullable setupInfoState)
        val setupInfoState by viewModel.setupInfoState.collectAsState()
        var setupInfoVisible by rememberSaveable { mutableStateOf(false) }
        LaunchedEffect(setupInfoState) {
            val s = setupInfoState ?: return@LaunchedEffect   // still loading — do nothing
            when {
                s.serverCount > 0 -> {
                    setupInfoVisible = false                  // loaded existing user: never show
                    if (!s.setupInfoShown) viewModel.markSetupInfoShown()
                }
                SetupInfo.shouldShow(s.setupInfoShown, s.serverCount) -> setupInfoVisible = true
                else -> setupInfoVisible = false              // flag already set
            }
        }
        if (setupInfoVisible) {
            ServerSetupInfoDialog(
                onDismiss = {
                    setupInfoVisible = false
                    viewModel.markSetupInfoShown()
                },
            )
        }
    }
}