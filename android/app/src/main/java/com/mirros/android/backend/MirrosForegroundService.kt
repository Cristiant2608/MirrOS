package com.mirros.android.backend

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.hardware.usb.UsbManager
import android.os.Build
import android.os.IBinder
import android.util.Log
import androidx.core.app.NotificationCompat
import com.mirros.android.MainActivity
import com.mirros.android.R

/**
 * Keeps the USB CoreDevice tunnel, embedded usbmuxd, and HEVC/audio streaming alive
 * while MirrOS is active.
 */
class MirrosForegroundService : Service() {
    companion object {
        private const val CHANNEL_ID = "mirros_usb_session"
        private const val NOTIF_ID = 27015
        private const val EXTRA_STATUS = "status"

        fun start(context: Context, status: String = "Duplicación USB activa") {
            if (!hasAuthorizedUsbDevice(context)) return
            val intent = Intent(context, MirrosForegroundService::class.java).apply {
                putExtra(EXTRA_STATUS, status)
            }
            try {
                context.startForegroundService(intent)
            } catch (e: IllegalStateException) {
                Log.w("MirrosForegroundService", "Foreground start is not allowed", e)
            } catch (e: SecurityException) {
                Log.w("MirrosForegroundService", "USB permission was revoked", e)
            }
        }

        private fun hasAuthorizedUsbDevice(context: Context): Boolean {
            val usb = context.getSystemService(UsbManager::class.java)
            return usb.deviceList.values.any { it.vendorId == 0x05AC && usb.hasPermission(it) }
        }

        fun stop(context: Context) {
            context.stopService(Intent(context, MirrosForegroundService::class.java))
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        createChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (!hasAuthorizedUsbDevice(this)) {
            stopSelf(startId)
            return START_NOT_STICKY
        }
        val status = intent?.getStringExtra(EXTRA_STATUS) ?: "Duplicación USB activa"
        val notification = buildNotification(status)
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                startForeground(
                    NOTIF_ID,
                    notification,
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE
                )
            } else {
                startForeground(NOTIF_ID, notification)
            }
        } catch (e: SecurityException) {
            Log.w("MirrosForegroundService", "USB permission was revoked during startup", e)
            stopSelf(startId)
        }
        return START_NOT_STICKY
    }

    private fun createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val nm = getSystemService(NotificationManager::class.java)
            val channel = NotificationChannel(
                CHANNEL_ID,
                "Sesión USB de MirrOS",
                NotificationManager.IMPORTANCE_LOW
            ).apply {
                description = "Mantiene activa la duplicación USB con el iPhone"
            }
            nm.createNotificationChannel(channel)
        }
    }

    private fun buildNotification(status: String): Notification {
        val launchIntent = Intent(this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_SINGLE_TOP
        }
        val piFlags = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        } else {
            PendingIntent.FLAG_UPDATE_CURRENT
        }
        val pi = PendingIntent.getActivity(this, 0, launchIntent, piFlags)

        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("MirrOS")
            .setContentText(status)
            .setSmallIcon(R.drawable.ic_launcher_fg)
            .setContentIntent(pi)
            .setOngoing(true)
            .build()
    }
}
