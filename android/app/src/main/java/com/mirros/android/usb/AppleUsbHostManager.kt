package com.mirros.android.usb

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.hardware.usb.UsbDevice
import android.hardware.usb.UsbDeviceConnection
import android.hardware.usb.UsbManager
import android.os.Build
import android.util.Log
import java.util.concurrent.ConcurrentHashMap

data class AttachedAppleUsb(
    val deviceName: String,
    val vendorId: Int,
    val productId: Int,
    val productName: String?,
    val serialNumber: String?,
    val fd: Int,
    val connection: UsbDeviceConnection
)

/**
 * Discovers Apple iOS devices over Android USB Host API (no root),
 * obtains UsbManager permission, opens UsbDeviceConnection, and hands
 * the raw Linux usbfs file descriptor into embedded NativeUsbmuxd.
 */
class AppleUsbHostManager(
    private val context: Context,
    private val onDevicesChanged: (List<AttachedAppleUsb>) -> Unit,
    private val onPermissionNeeded: (UsbDevice) -> Unit = {},
    private val onLog: (String) -> Unit = {}
) {
    companion object {
        private const val TAG = "AppleUsbHostManager"
        const val ACTION_USB_PERMISSION = "com.mirros.android.USB_PERMISSION"
        const val APPLE_VID = 0x05AC
        private const val PID_RANGE_LOW = 0x1290
        private const val PID_RANGE_MAX = 0x12BF

        fun isAppleIosDevice(device: UsbDevice): Boolean {
            return device.vendorId == APPLE_VID
        }
    }

    private val usbManager = context.getSystemService(Context.USB_SERVICE) as UsbManager
    private val attached = ConcurrentHashMap<String, AttachedAppleUsb>()
    private val pendingPermissions = ConcurrentHashMap<String, Boolean>()
    private var registered = false

    private val receiver = object : BroadcastReceiver() {
        override fun onReceive(ctx: Context?, intent: Intent?) {
            val action = intent?.action ?: return
            val device: UsbDevice? = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                intent.getParcelableExtra(UsbManager.EXTRA_DEVICE, UsbDevice::class.java)
            } else {
                @Suppress("DEPRECATION")
                intent.getParcelableExtra(UsbManager.EXTRA_DEVICE)
            }

            when (action) {
                ACTION_USB_PERMISSION -> {
                    val granted = intent.getBooleanExtra(UsbManager.EXTRA_PERMISSION_GRANTED, false)
                    if (device != null) {
                        pendingPermissions.remove(device.deviceName)
                        if (granted) {
                            log("Permiso USB concedido para ${device.productName ?: device.deviceName}")
                            openAndAttach(device)
                        } else {
                            log("Permiso USB denegado por el usuario para ${device.deviceName}")
                            notifyListeners()
                        }
                    }
                }
                UsbManager.ACTION_USB_DEVICE_ATTACHED -> {
                    if (device != null && isAppleIosDevice(device)) {
                        log("iPhone detectado por USB: %04x:%04x".format(device.vendorId, device.productId))
                        handleAppleDevice(device)
                    }
                }
                UsbManager.ACTION_USB_DEVICE_DETACHED -> {
                    if (device != null) {
                        detachDevice(device.deviceName)
                    }
                }
            }
        }
    }

    fun start() {
        if (!registered) {
            val filter = IntentFilter().apply {
                addAction(ACTION_USB_PERMISSION)
                addAction(UsbManager.ACTION_USB_DEVICE_ATTACHED)
                addAction(UsbManager.ACTION_USB_DEVICE_DETACHED)
            }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                context.registerReceiver(receiver, filter, Context.RECEIVER_NOT_EXPORTED)
            } else {
                @Suppress("UnspecifiedRegisterReceiverFlag")
                context.registerReceiver(receiver, filter)
            }
            registered = true
        }
        scanConnectedDevices()
    }

    fun stop() {
        if (registered) {
            runCatching { context.unregisterReceiver(receiver) }
            registered = false
        }
        for (name in attached.keys.toList()) {
            detachDevice(name)
        }
        pendingPermissions.clear()
    }

    fun scanConnectedDevices() {
        val currentMap = usbManager.deviceList
        val currentNames = currentMap.keys

        if (currentMap.isEmpty()) {
            log("UsbManager: 0 dispositivos USB visibles (si usas USB-C a USB-C, verifica rol USB = Este dispositivo)")
        } else {
            for (d in currentMap.values) {
                log("UsbManager ve: ${d.deviceName} VID=%04x PID=%04x perm=${usbManager.hasPermission(d)} name=${d.productName}".format(d.vendorId, d.productId))
            }
        }

        // Clean up any devices that disappeared without a broadcast
        for (name in attached.keys.toList()) {
            if (name !in currentNames) {
                detachDevice(name)
            }
        }

        // Discover Apple iOS devices
        for (device in currentMap.values) {
            if (isAppleIosDevice(device)) {
                handleAppleDevice(device)
            }
        }
        notifyListeners()
    }

    fun handleIncomingDevice(device: UsbDevice) {
        if (isAppleIosDevice(device)) {
            handleAppleDevice(device)
        }
    }

    private fun handleAppleDevice(device: UsbDevice) {
        if (attached.containsKey(device.deviceName)) {
            return
        }
        if (usbManager.hasPermission(device)) {
            openAndAttach(device)
        } else {
            if (pendingPermissions.putIfAbsent(device.deviceName, true) == null) {
                log("Solicitando permiso USB para ${device.productName ?: "iPhone"}…")
                onPermissionNeeded(device)
                val flags = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                    PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE
                } else {
                    PendingIntent.FLAG_UPDATE_CURRENT
                }
                val permIntent = Intent(ACTION_USB_PERMISSION).apply {
                    setPackage(context.packageName)
                }
                val pi = PendingIntent.getBroadcast(context, device.deviceId, permIntent, flags)
                usbManager.requestPermission(device, pi)
            }
        }
    }

    private fun openAndAttach(device: UsbDevice) {
        if (!isAppleIosDevice(device) || !usbManager.hasPermission(device) ||
            usbManager.deviceList[device.deviceName] != device) return
        if (attached.containsKey(device.deviceName)) return
        val conn = try {
            usbManager.openDevice(device)
        } catch (t: Throwable) {
            log("Error abriendo dispositivo USB: ${t.message}")
            null
        }
        if (conn == null) {
            log("No se pudo abrir conexión USB para ${device.deviceName}")
            return
        }

        val fd = conn.fileDescriptor
        if (fd < 0) {
            log("Descriptor USB inválido (-1) para ${device.deviceName}")
            conn.close()
            return
        }

        val serial = runCatching { conn.serial }.getOrNull()
        val info = AttachedAppleUsb(
            deviceName = device.deviceName,
            vendorId = device.vendorId,
            productId = device.productId,
            productName = runCatching { device.productName }.getOrNull(),
            serialNumber = serial,
            fd = fd,
            connection = conn
        )
        attached[device.deviceName] = info
        log("USB abierto fd=$fd (${info.productName ?: "iPhone"} %04x:%04x)".format(info.vendorId, info.productId))
        NativeUsbmuxd.attachUsbDevice(fd)
        notifyListeners()
    }

    private fun detachDevice(deviceName: String) {
        val removed = attached.remove(deviceName) ?: return
        pendingPermissions.remove(deviceName)
        log("Dispositivo USB desconectado: $deviceName (fd=${removed.fd})")
        NativeUsbmuxd.detachUsbDevice(removed.fd)
        // Small grace delay so libusb_close finishes before Android closes the fd
        runCatching { Thread.sleep(80) }
        runCatching { removed.connection.close() }
        notifyListeners()
    }

    fun getAttachedDevices(): List<AttachedAppleUsb> = attached.values.toList()

    private fun notifyListeners() {
        onDevicesChanged(attached.values.toList())
    }

    private fun log(msg: String) {
        Log.i(TAG, msg)
        onLog(msg)
    }
}
