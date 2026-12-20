package com.nexusadmin.agent

import android.Manifest
import android.app.ActivityManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.projection.MediaProjectionManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.os.PowerManager
import android.os.StatFs
import android.provider.Settings
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity() {

    private lateinit var prefs: SecurePrefs
    private lateinit var txtStatus: TextView
    private lateinit var edtServerUrl: EditText
    private lateinit var edtEnrollCode: EditText
    private lateinit var edtDeviceName: EditText
    private val http = OkHttpClient()
    private val executor = Executors.newSingleThreadExecutor()

    private val screenCastLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { res ->
        if (res.resultCode == RESULT_OK && res.data != null) {
            val svc = Intent(this, NexusAgentService::class.java).apply {
                action = NexusAgentService.ACTION_SET_PROJECTION
                putExtra(NexusAgentService.EXTRA_RESULT_CODE, res.resultCode)
                putExtra(NexusAgentService.EXTRA_RESULT_DATA, res.data)
            }
            ContextCompat.startForegroundService(this, svc)
            Toast.makeText(this, "Live Screen Sharing Enabled!", Toast.LENGTH_SHORT).show()
            refreshStatus()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        prefs = SecurePrefs(this)

        txtStatus = findViewById(R.id.txtStatus)
        edtServerUrl = findViewById(R.id.edtServerUrl)
        edtEnrollCode = findViewById(R.id.edtEnrollCode)
        edtDeviceName = findViewById(R.id.edtDeviceName)

        edtServerUrl.setText(prefs.serverUrl)
        edtDeviceName.setText(prefs.deviceName ?: "${Build.MANUFACTURER} ${Build.MODEL}")

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 100)
            }
        }

        findViewById<Button>(R.id.btnEnroll).setOnClickListener { startEnrollment() }
        findViewById<Button>(R.id.btnAccessibility).setOnClickListener {
            startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
        }
        findViewById<Button>(R.id.btnBattery).setOnClickListener {
            val pm = getSystemService(Context.POWER_SERVICE) as PowerManager
            if (!pm.isIgnoringBatteryOptimizations(packageName)) {
                val intent = Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS).apply {
                    data = Uri.parse("package:$packageName")
                }
                startActivity(intent)
            } else {
                Toast.makeText(this, "Battery optimization already disabled", Toast.LENGTH_SHORT).show()
            }
        }
        findViewById<Button>(R.id.btnScreenCast).setOnClickListener {
            val mgr = getSystemService(Context.MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
            screenCastLauncher.launch(mgr.createScreenCaptureIntent())
        }
        findViewById<Button>(R.id.btnDeregister).setOnClickListener {
            startService(Intent(this, NexusAgentService::class.java).apply {
                action = NexusAgentService.ACTION_STOP
            })
            prefs.clear()
            refreshStatus()
            Toast.makeText(this, "Credentials cleared", Toast.LENGTH_SHORT).show()
        }

        if (prefs.deviceToken != null) {
            ContextCompat.startForegroundService(
                this,
                Intent(this, NexusAgentService::class.java).apply { action = NexusAgentService.ACTION_START }
            )
        }
        refreshStatus()
    }

    override fun onResume() {
        super.onResume()
        refreshStatus()
    }

    private fun refreshStatus() {
        val enrolled = prefs.deviceToken != null
        val accEnabled = NexusAccessibilityService.instance != null
        val screenReady = NexusAgentService.hasScreenPermission
        txtStatus.text = buildString {
            append("Enrollment: ${if (enrolled) "Approved (${prefs.deviceUid})" else "Not Enrolled"}\n")
            append("Connection: ${NexusAgentService.currentStatus}\n")
            append("Accessibility (Touch): ${if (accEnabled) "Enabled" else "Off"}\n")
            append("Screen Share: ${if (screenReady) "Ready" else "Tap Step 3 to Enable"}")
        }
    }

    private fun startEnrollment() {
        val server = edtServerUrl.text.toString().trim().trimEnd('/')
        val code = edtEnrollCode.text.toString().trim()
        val name = edtDeviceName.text.toString().trim().ifEmpty { Build.MODEL }
        if (!server.startsWith("http")) {
            Toast.makeText(this, "Enter a valid Server URL", Toast.LENGTH_SHORT).show()
            return
        }
        prefs.serverUrl = server
        prefs.deviceName = name
        txtStatus.text = "Requesting enrollment..."

        executor.execute {
            try {
                val am = getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
                val mi = ActivityManager.MemoryInfo()
                am.getMemoryInfo(mi)
                val stat = StatFs(Environment.getDataDirectory().path)

                val bodyJson = JSONObject()
                    .put("name", name)
                    .put("hostname", Build.MODEL)
                    .put("os_name", "Android")
                    .put("os_version", Build.VERSION.RELEASE)
                    .put("cpu_model", Build.HARDWARE)
                    .put("cpu_cores", Runtime.getRuntime().availableProcessors())
                    .put("ram_total_bytes", mi.totalMem)
                    .put("storage_total_bytes", stat.totalBytes)
                    .put("storage_available_bytes", stat.availableBytes)
                    .put("agent_version", "1.4.0")
                    .put("enrollment_code", code)

                val req = Request.Builder()
                    .url("$server/api/v1/devices/enroll")
                    .post(bodyJson.toString().toRequestBody("application/json".toMediaType()))
                    .build()

                val resp = http.newCall(req).execute()
                if (!resp.isSuccessful) {
                    runOnUiThread { txtStatus.text = "Enroll failed: HTTP ${resp.code}" }
                    return@execute
                }
                val resObj = JSONObject(resp.body!!.string())
                val uid = resObj.getString("device_uid")
                val secret = resObj.getString("claim_secret")
                prefs.deviceUid = uid
                runOnUiThread { txtStatus.text = "Waiting for Admin approval ($uid)..." }

                val deadline = System.currentTimeMillis() + 300_000L
                while (System.currentTimeMillis() < deadline) {
                    Thread.sleep(3000)
                    val claimReq = Request.Builder()
                        .url("$server/api/v1/devices/enroll/$uid/claim")
                        .post(
                            JSONObject().put("claim_secret", secret).toString()
                                .toRequestBody("application/json".toMediaType())
                        )
                        .build()
                    val claimResp = http.newCall(claimReq).execute()
                    if (claimResp.isSuccessful) {
                        val claimObj = JSONObject(claimResp.body!!.string())
                        val status = claimObj.optString("registration_status")
                        if (status == "approved" && !claimObj.isNull("device_token")) {
                            prefs.deviceToken = claimObj.getString("device_token")
                            runOnUiThread {
                                ContextCompat.startForegroundService(
                                    this,
                                    Intent(this, NexusAgentService::class.java).apply {
                                        action = NexusAgentService.ACTION_START
                                    }
                                )
                                refreshStatus()
                                Toast.makeText(this, "Approved & Connected!", Toast.LENGTH_LONG).show()
                            }
                            return@execute
                        }
                    }
                }
                runOnUiThread { txtStatus.text = "Timed out waiting for Admin approval." }
            } catch (e: Exception) {
                runOnUiThread { txtStatus.text = "Error: ${e.message}" }
            }
        }
    }
}
