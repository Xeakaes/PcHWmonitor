package com.Obscrum.pchwmonitor.ui

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts.RequestMultiplePermissions
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.ContextCompat

/**
 * Requests the runtime permissions needed for LAN monitoring and notifications.
 *
 * - `ACCESS_LOCAL_NETWORK` is requested on SDK ≥ 37 (Android 17+), when missing.
 * - `POST_NOTIFICATIONS` is requested on SDK ≥ 33 only when [notificationsNeeded] is true.
 *
 * Result handling is a no-op: the connection loop already retries, so a granted
 * permission simply lets the next retry succeed. A denial is silently accepted.
 */
@Composable
fun RequestRuntimePermissions(notificationsNeeded: Boolean) {
    val context = LocalContext.current
    val launcher = rememberLauncherForActivityResult(RequestMultiplePermissions()) {
        // No-op: the connection loop already retries; a granted permission lets
        // the next retry connect. A denial is silently accepted.
    }

    LaunchedEffect(notificationsNeeded) {
        val missing = buildList {
            if (Build.VERSION.SDK_INT >= 37) {
                add(Manifest.permission.ACCESS_LOCAL_NETWORK)
            }
            if (notificationsNeeded && Build.VERSION.SDK_INT >= 33) {
                add(Manifest.permission.POST_NOTIFICATIONS)
            }
        }.filter {
            ContextCompat.checkSelfPermission(context, it) != PackageManager.PERMISSION_GRANTED
        }
        if (missing.isNotEmpty()) {
            launcher.launch(missing.toTypedArray())
        }
    }
}
