package com.nexusadmin.agent

import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Handler
import android.os.HandlerThread
import android.util.DisplayMetrics
import android.view.WindowManager
import java.io.ByteArrayOutputStream
import java.util.zip.Adler32

class ScreenStreamer(
    private val context: Context,
    private val onJpegFrame: (ByteArray) -> Unit
) {
    private var projection: MediaProjection? = null
    private var virtualDisplay: VirtualDisplay? = null
    private var imageReader: ImageReader? = null
    private var handlerThread: HandlerThread? = null
    private var handler: Handler? = null

    @Volatile
    var isStreaming = false
        private set

    @Volatile
    var maxWidth = 1080
    @Volatile
    var jpegQuality = 82

    private var lastAdler: Long = -1L
    private var lastSentMs: Long = 0L

    fun setProjection(resultCode: Int, data: Intent) {
        val mgr = context.getSystemService(Context.MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
        projection?.stop()
        projection = mgr.getMediaProjection(resultCode, data)
    }

    fun hasProjection(): Boolean = projection != null

    fun startStreaming() {
        val proj = projection ?: return
        if (isStreaming) return

        val wm = context.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val dm = DisplayMetrics()
        @Suppress("DEPRECATION")
        wm.defaultDisplay.getRealMetrics(dm)

        val scale = if (dm.widthPixels > maxWidth) maxWidth.toFloat() / dm.widthPixels else 1f
        val width = (dm.widthPixels * scale).toInt().coerceAtLeast(360)
        val height = (dm.heightPixels * scale).toInt().coerceAtLeast(640)

        handlerThread = HandlerThread("NexusScreenCapture").apply { start() }
        handler = Handler(handlerThread!!.looper)

        imageReader = ImageReader.newInstance(width, height, PixelFormat.RGBA_8888, 2)
        imageReader?.setOnImageAvailableListener({ reader ->
            val now = System.currentTimeMillis()
            if (now - lastSentMs < 65) {
                reader.acquireLatestImage()?.close()
                return@setOnImageAvailableListener
            }
            val img = reader.acquireLatestImage() ?: return@setOnImageAvailableListener
            try {
                val plane = img.planes[0]
                val buffer = plane.buffer
                val pixelStride = plane.pixelStride
                val rowStride = plane.rowStride
                val rowPadding = rowStride - pixelStride * width

                val fullBmp = Bitmap.createBitmap(
                    width + rowPadding / pixelStride,
                    height,
                    Bitmap.Config.ARGB_8888
                )
                fullBmp.copyPixelsFromBuffer(buffer)
                val cropped = Bitmap.createBitmap(fullBmp, 0, 0, width, height)
                fullBmp.recycle()

                val out = ByteArrayOutputStream()
                cropped.compress(Bitmap.CompressFormat.JPEG, jpegQuality, out)
                cropped.recycle()
                val bytes = out.toByteArray()

                val adler = Adler32().apply { update(bytes) }.value
                if (adler != lastAdler || (now - lastSentMs) > 1000) {
                    lastAdler = adler
                    lastSentMs = now
                    onJpegFrame(bytes)
                }
            } catch (_: Exception) {
            } finally {
                img.close()
            }
        }, handler)

        virtualDisplay = proj.createVirtualDisplay(
            "NexusScreen",
            width,
            height,
            dm.densityDpi,
            DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
            imageReader!!.surface,
            null,
            handler
        )
        isStreaming = true
    }

    fun stopStreaming() {
        isStreaming = false
        virtualDisplay?.release()
        virtualDisplay = null
        imageReader?.close()
        imageReader = null
        handlerThread?.quitSafely()
        handlerThread = null
        handler = null
    }

    fun releaseAll() {
        stopStreaming()
        projection?.stop()
        projection = null
    }
}
