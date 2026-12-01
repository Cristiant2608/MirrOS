package com.mirros.android.usb

import android.util.Log

/**
 * JNI bridge to the embedded native usbmuxd + libusb + libplist engine
 * (`libmirros_usbmuxd.so`), running without root on 127.0.0.1:<port>.
 */
object NativeUsbmuxd {
    private const val TAG = "NativeUsbmuxd"

    @Volatile
    private var loaded = false

    @Synchronized
    fun ensureLoaded(): Boolean {
        if (loaded) return true
        return try {
            System.loadLibrary("mirros_usbmuxd")
            loaded = true
            Log.i(TAG, "Loaded libmirros_usbmuxd.so")
            true
        } catch (t: Throwable) {
            Log.e(TAG, "Failed loading libmirros_usbmuxd.so", t)
            false
        }
    }

    fun startServer(configDir: String, port: Int = 27015): Boolean {
        if (!ensureLoaded()) return false
        return nativeStartServer(configDir, port)
    }

    fun attachUsbDevice(fd: Int) {
        if (!ensureLoaded() || fd < 0) return
        nativeAttachUsbDevice(fd)
    }

    fun detachUsbDevice(fd: Int) {
        if (!ensureLoaded() || fd < 0) return
        nativeDetachUsbDevice(fd)
    }

    fun stopServer() {
        if (!loaded) return
        nativeStopServer()
    }

    fun getDeviceCount(): Int {
        if (!loaded) return 0
        return nativeGetDeviceCount()
    }

    private external fun nativeStartServer(configDir: String, port: Int): Boolean
    private external fun nativeAttachUsbDevice(fd: Int)
    private external fun nativeDetachUsbDevice(fd: Int)
    private external fun nativeStopServer()
    private external fun nativeGetDeviceCount(): Int
}
