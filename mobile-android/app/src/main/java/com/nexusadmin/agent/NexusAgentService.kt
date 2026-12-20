package com.nexusadmin.agent

import android.app.ActivityManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Environment
import android.os.IBinder
import android.os.StatFs
import android.os.SystemClock
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString.Companion.toByteString
import org.json.JSONObject
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.TimeUnit

class NexusAgentService : Service() {

    companion object {
        const val ACTION_START = "com.nexusadmin.agent.START"
        const val ACTION_SET_PROJECTION = "com.nexusadmin.agent.SET_PROJECTION"
        const val ACTION_STOP = "com.nexusadmin.agent.STOP"
        const val EXTRA_RESULT_CODE = "result_code"
        const val EXTRA_RESULT_DATA = "result_data"
        private const val CHANNEL_ID = "nexus_agent_channel"
        private const val NOTIF_ID = 101

        @Volatile
        var currentStatus: String = "Disconnected"
            private set

        @Volatile
        var hasScreenPermission: Boolean = false
            private set
    }

    private lateinit var prefs: SecurePrefs
    private val client = OkHttpClient.Builder()
        .pingInterval(20, TimeUnit.SECONDS)
        .build()
    private val scheduler = Executors.newSingleThreadScheduledExecutor()

    private var webSocket: WebSocket? = null
    private var metricsTask: ScheduledFuture<*>? = null
    private var reconnectDelaySec = 2L
    private var stopped = false
    private lateinit var streamer: ScreenStreamer

    override fun onCreate() {
        super.onCreate()
        prefs = SecurePrefs(this)
        streamer = ScreenStreamer(this) { jpegBytes ->
            webSocket?.send(jpegBytes.toByteString())
        }
        createNotificationChannel()
        startForeground(NOTIF_ID, buildNotification("Initializing..."))
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> {
                stopped = true
                streamer.releaseAll()
                hasScreenPermission = false
                webSocket?.close(1000, "Stopped by user")
                stopSelf()
                return START_NOT_STICKY
            }
            ACTION_SET_PROJECTION -> {
                val code = intent.getIntExtra(EXTRA_RESULT_CODE, -1)
                @Suppress("DEPRECATION")
                val data = intent.getParcelableExtra<Intent>(EXTRA_RESULT_DATA)
                if (code != -1 && data != null) {
                    streamer.setProjection(code, data)
                    hasScreenPermission = true
                    updateNotif("Connected (Screen Share Ready)")
                }
            }
        }

        if (webSocket == null && !stopped && prefs.deviceToken != null) {
            connectWebSocket()
        }
        return START_STICKY
    }

    private fun connectWebSocket() {
        val token = prefs.deviceToken ?: return
        val wsBase = prefs.serverUrl
            .replace("https://", "wss://")
            .replace("http://", "ws://")
        val req = Request.Builder()
            .url("$wsBase/ws/agent")
            .addHeader("Authorization", "Bearer $token")
            .build()

        currentStatus = "Connecting..."
        updateNotif(currentStatus)

        webSocket = client.newWebSocket(req, object : WebSocketListener() {
            override fun onOpen(ws: WebSocket, response: Response) {
                reconnectDelaySec = 2L
                currentStatus = "Connected"
                updateNotif("Connected to NEXUS ADMIN")
                startMetricsLoop(ws)
            }

            override fun onMessage(ws: WebSocket, text: String) {
                try {
                    val msg = JSONObject(text)
                    when (msg.optString("type")) {
                        "remote_start" -> {
                            val admin = msg.optString("admin_username", "Administrator")
                            updateNotif("Live Session Active ($admin)")
                            if (streamer.hasProjection()) {
                                streamer.startStreaming()
                            }
                        }
                        "remote_stop" -> {
                            streamer.stopStreaming()
                            updateNotif("Connected to NEXUS ADMIN")
                        }
                        "remote_quality" -> {
                            streamer.maxWidth = msg.optInt("max_width", 1080)
                            streamer.jpegQuality = msg.optInt("quality", 82)
                        }
                        "remote_input" -> {
                            val ev = msg.optJSONObject("event") ?: return
                            handleRemoteInput(ev)
                        }
                        "command" -> {
                            val reqId = msg.optString("request_id")
                            val action = msg.optString("action")
                            val result = JSONObject()
                            if (action == "ping") {
                                result.put("ok", true).put("pong", true)
                            } else {
                                result.put("ok", false).put("error", "Unsupported on Android")
                            }
                            ws.send(
                                JSONObject()
                                    .put("type", "command_result")
                                    .put("request_id", reqId)
                                    .put("result", result)
                                    .toString()
                            )
                        }
                    }
                } catch (_: Exception) {
                }
            }

            override fun onClosed(ws: WebSocket, code: Int, reason: String) {
                cleanupAndReconnect("Disconnected")
            }

            override fun onFailure(ws: WebSocket, t: Throwable, response: Response?) {
                cleanupAndReconnect("Reconnecting...")
            }
        })
    }

    private fun handleRemoteInput(ev: JSONObject) {
        val acc = NexusAccessibilityService.instance ?: return
        when (ev.optString("type")) {
            "android_tap" -> acc.performTap(ev.optDouble("x", 0.5), ev.optDouble("y", 0.5))
            "android_swipe" -> acc.performSwipe(
                ev.optDouble("x1", 0.5),
                ev.optDouble("y1", 0.7),
                ev.optDouble("x2", 0.5),
                ev.optDouble("y2", 0.3),
                ev.optLong("duration_ms", 250L)
            )
            "android_nav" -> acc.performNav(ev.optString("action"))
            "android_text" -> acc.inputText(ev.optString("text", ""))
        }
    }

    private fun startMetricsLoop(ws: WebSocket) {
        metricsTask?.cancel(false)
        metricsTask = scheduler.scheduleAtFixedRate({
            try {
                val am = getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
                val mi = ActivityManager.MemoryInfo()
                am.getMemoryInfo(mi)
                val ramUsed = (mi.totalMem - mi.availMem).coerceAtLeast(0L)
                val ramPct = if (mi.totalMem > 0) (ramUsed * 100.0 / mi.totalMem) else 0.0

                val stat = StatFs(Environment.getDataDirectory().path)
                val totalDisk = stat.totalBytes
                val availDisk = stat.availableBytes
                val usedDisk = (totalDisk - availDisk).coerceAtLeast(0L)
                val diskPct = if (totalDisk > 0) (usedDisk * 100.0 / totalDisk) else 0.0

                val data = JSONObject()
                    .put("cpu_percent", 0.0)
                    .put("ram_used_bytes", ramUsed)
                    .put("ram_percent", ramPct)
                    .put("storage_used_bytes", usedDisk)
                    .put("storage_available_bytes", availDisk)
                    .put("storage_percent", diskPct)
                    .put("net_sent_bps", 0.0)
                    .put("net_recv_bps", 0.0)
                    .put("uptime_seconds", SystemClock.elapsedRealtime() / 1000L)

                ws.send(JSONObject().put("type", "metrics").put("data", data).toString())
            } catch (_: Exception) {
            }
        }, 1, 8, TimeUnit.SECONDS)
    }

    private fun cleanupAndReconnect(status: String) {
        metricsTask?.cancel(false)
        streamer.stopStreaming()
        webSocket = null
        currentStatus = status
        updateNotif(status)
        if (!stopped && prefs.deviceToken != null) {
            val delay = reconnectDelaySec
            reconnectDelaySec = (reconnectDelaySec * 2).coerceAtMost(60L)
            scheduler.schedule({ connectWebSocket() }, delay, TimeUnit.SECONDS)
        }
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val ch = NotificationChannel(
                CHANNEL_ID,
                "NEXUS Android Agent",
                NotificationManager.IMPORTANCE_LOW
            )
            getSystemService(NotificationManager::class.java).createNotificationChannel(ch)
        }
    }

    private fun buildNotification(text: String): Notification {
        val pi = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE
        )
        return Notification.Builder(this, CHANNEL_ID)
            .setContentTitle("NEXUS Android Agent")
            .setContentText(text)
            .setSmallIcon(android.R.drawable.stat_sys_upload_done)
            .setContentIntent(pi)
            .setOngoing(true)
            .build()
    }

    private fun updateNotif(text: String) {
        val nm = getSystemService(NotificationManager::class.java)
        nm.notify(NOTIF_ID, buildNotification(text))
    }

    override fun onDestroy() {
        stopped = true
        metricsTask?.cancel(false)
        streamer.releaseAll()
        scheduler.shutdownNow()
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null
}
