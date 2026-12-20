package com.nexusadmin.agent

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import androidx.core.content.ContextCompat

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == Intent.ACTION_BOOT_COMPLETED) {
            val prefs = SecurePrefs(context)
            if (prefs.deviceToken != null) {
                val svc = Intent(context, NexusAgentService::class.java).apply {
                    action = NexusAgentService.ACTION_START
                }
                ContextCompat.startForegroundService(context, svc)
            }
        }
    }
}
