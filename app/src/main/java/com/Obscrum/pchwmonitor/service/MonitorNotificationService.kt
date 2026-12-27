package com.Obscrum.pchwmonitor.service

import androidx.annotation.RequiresApi
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import com.Obscrum.pchwmonitor.MainActivity
import com.Obscrum.pchwmonitor.R
import com.Obscrum.pchwmonitor.data.network.ConnectionState
import com.Obscrum.pchwmonitor.domain.model.SystemStatus
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

class MonitorNotificationService : Service() {

    companion object {
        const val CHANNEL_ID = "pchw_monitor_metrics"
        const val NOTIFICATION_ID = 1001
        const val TIMEOUT_NOTIFICATION_ID = 1002

        private val _isRunning = MutableStateFlow(false)
        val isRunning: StateFlow<Boolean> = _isRunning.asStateFlow()

        private val _connectionState = MutableStateFlow(ConnectionState.DISCONNECTED)
        private val _currentStatus = MutableStateFlow<SystemStatus?>(null)
        private val _serverName = MutableStateFlow<String?>(null)
        private var _instance: MonitorNotificationService? = null

        fun start(context: Context) {
            val intent = Intent(context, MonitorNotificationService::class.java)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                context.startForegroundService(intent)
            } else {
                context.startService(intent)
            }
        }

        fun stop(context: Context) {
            context.stopService(Intent(context, MonitorNotificationService::class.java))
        }

        fun updateConnectionState(state: ConnectionState) {
            _connectionState.value = state
            _instance?.updateNotification()
        }

        fun updateStatus(status: SystemStatus?) {
            _currentStatus.value = status
            _instance?.updateNotification()
        }

        fun updateServerName(name: String?) {
            _serverName.value = name
            _instance?.updateNotification()
        }
    }

    private val scope = CoroutineScope(Dispatchers.Main + SupervisorJob())
    private var notificationManager: NotificationManager? = null

    override fun onCreate() {
        super.onCreate()
        _instance = this
        notificationManager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        createNotificationChannel()
        _isRunning.value = true
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        startForeground(NOTIFICATION_ID, buildNotification())
        return START_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        super.onDestroy()
        _instance = null
        scope.cancel()
        _isRunning.value = false
    }

    @RequiresApi(Build.VERSION_CODES.P)
    override fun onTimeout(startId: Int) {
        handleFgsTimeout(startId)
    }

    @RequiresApi(Build.VERSION_CODES.VANILLA_ICE_CREAM)
    override fun onTimeout(startId: Int, fgsType: Int) {
        handleFgsTimeout(startId)
    }

    // finding 031 (option b): Android 17+ ends a foreground service after the
    // 6-hour background limit by calling onTimeout. Tell the user monitoring
    // paused (non-ongoing notification, separate id), then stop cleanly.
    // onDestroy resets _isRunning/_instance so no stuck state remains.
    private fun handleFgsTimeout(startId: Int) {
        notificationManager?.notify(TIMEOUT_NOTIFICATION_ID, buildTimeoutNotification())
        stopForeground(true)
        stopSelf(startId)
    }

    private fun buildTimeoutNotification(): android.app.Notification {
        val openAppIntent = Intent(this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
        }
        val pendingIntent = PendingIntent.getActivity(
            this, 0, openAppIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(getString(R.string.app_name))
            .setContentText(getString(R.string.fgs_timeout_paused))
            .setStyle(NotificationCompat.BigTextStyle().bigText(getString(R.string.fgs_timeout_paused)))
            .setOngoing(false)
            .setContentIntent(pendingIntent)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .build()
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                getString(R.string.notification_channel_name),
                NotificationManager.IMPORTANCE_LOW,
            ).apply {
                description = getString(R.string.notification_channel_description)
                setShowBadge(false)
            }
            notificationManager?.createNotificationChannel(channel)
        }
    }

    private fun buildNotification(): android.app.Notification {
        val status = _currentStatus.value
        val connection = _connectionState.value

        val contentText = when (connection) {
            ConnectionState.CONNECTED -> {
                if (status != null) buildMetricsText(status)
                else getString(R.string.notification_waiting_data)
            }
            ConnectionState.CONNECTING -> getString(R.string.notification_connecting)
            ConnectionState.DISCONNECTED -> getString(R.string.notification_disconnected)
        }

        val expandedText = if (status != null && connection == ConnectionState.CONNECTED) {
            buildExpandedText(status)
        } else {
            contentText
        }

        val openAppIntent = Intent(this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
        }
        val pendingIntent = PendingIntent.getActivity(
            this, 0, openAppIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(
                _serverName.value?.ifBlank { getString(R.string.default_server_name) }
                    ?: getString(R.string.app_name),
            )
            .setContentText(contentText)
            .setStyle(NotificationCompat.BigTextStyle().bigText(expandedText))
            .setOngoing(true)
            .setContentIntent(pendingIntent)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .build()
    }

    private fun buildMetricsText(status: SystemStatus): String {
        val parts = mutableListOf<String>()
        status.cpu?.let { cpu ->
            cpu.usagePct?.let { parts.add(getString(R.string.notif_cpu_usage, it)) }
            cpu.tempC?.let { parts.add(getString(R.string.notif_cpu_temp, it)) }
        }
        status.gpu?.let { gpu ->
            gpu.tempC?.let { parts.add(getString(R.string.notif_gpu_temp, it)) }
            gpu.hotspotC?.let { parts.add(getString(R.string.notif_gpu_hotspot, it)) }
        }
        status.ram?.let { ram ->
            ram.usagePct?.let { parts.add(getString(R.string.notif_ram_usage, it)) }
        }
        status.fps?.let { fps ->
            fps.current?.let { parts.add(getString(R.string.notif_fps, it)) }
        }
        return parts.joinToString(" · ").ifEmpty { getString(R.string.notification_waiting_data) }
    }

    private fun buildExpandedText(status: SystemStatus): String {
        val lines = mutableListOf<String>()
        status.cpu?.let { cpu ->
            lines.add(getString(R.string.notif_section_cpu))
            cpu.usagePct?.let { lines.add("  " + getString(R.string.notif_label_usage, it)) }
            cpu.tempC?.let { lines.add("  " + getString(R.string.notif_label_temp, it)) }
            cpu.clockMhz?.let { lines.add("  " + getString(R.string.notif_label_freq, it)) }
            cpu.powerW?.let { lines.add("  " + getString(R.string.notif_label_power, it)) }
        }
        status.gpu?.let { gpu ->
            lines.add(getString(R.string.notif_section_gpu))
            gpu.tempC?.let { lines.add("  " + getString(R.string.notif_label_temp, it)) }
            gpu.hotspotC?.let { lines.add("  " + getString(R.string.notif_label_hotspot, it)) }
            gpu.usagePct?.let { lines.add("  " + getString(R.string.notif_label_usage, it)) }
            gpu.coreClockMhz?.let { lines.add("  " + getString(R.string.notif_label_freq, it)) }
            gpu.powerW?.let { lines.add("  " + getString(R.string.notif_label_power, it)) }
        }
        status.ram?.let { ram ->
            lines.add(getString(R.string.notif_section_ram))
            ram.usagePct?.let { lines.add("  " + getString(R.string.notif_label_usage, it)) }
            ram.usedGb?.let { lines.add("  " + getString(R.string.notif_label_used, it)) }
        }
        status.fps?.let { fps ->
            lines.add(getString(R.string.notif_section_fps))
            fps.current?.let { lines.add("  " + getString(R.string.notif_line_fps, it)) }
            fps.onePercentLow?.let { lines.add("  " + getString(R.string.notif_line_low1, it)) }
        }
        return lines.joinToString("\n").ifEmpty { getString(R.string.notification_waiting_data) }
    }

    private fun updateNotification() {
        notificationManager?.notify(NOTIFICATION_ID, buildNotification())
    }
}
