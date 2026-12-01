package com.mirros.android.backend

import android.content.Context
import android.util.Log
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

data class InspectedIosDevice(
    val udid: String,
    val name: String,
    val model: String,
    val productType: String,
    val version: String,
    val paired: Boolean,
    val developerMode: Boolean,
    val developerModeRevealed: Boolean,
    val userspaceSupported: Boolean
)

data class BackendSessionState(
    val phase: String,
    val message: String,
    val udid: String?,
    val port: Int,
    val device: InspectedIosDevice?,
    val error: String?
)

object PythonBackend {
    private const val TAG = "PythonBackend"
    const val USBMUX_PORT = 27015
    const val STREAM_HTTP_PORT = 8765

    @Volatile
    private var module: PyObject? = null

    @Synchronized
    fun init(context: Context): Boolean {
        return try {
            val py = Python.getInstance()
            val mod = py.getModule("mirros_android_backend")
            val homeDir = File(context.filesDir, "mirros_home").apply { mkdirs() }.absolutePath
            val cacheDir = File(context.cacheDir, "mirros_cache").apply { mkdirs() }.absolutePath
            val lockdownDir = File(context.filesDir, "lockdown").apply { mkdirs() }.absolutePath
            val res = mod.callAttr("init_env", homeDir, cacheDir, lockdownDir, USBMUX_PORT).toString()
            Log.i(TAG, "init_env => $res")
            module = mod
            true
        } catch (t: Throwable) {
            Log.e(TAG, "Failed initializing Python backend", t)
            false
        }
    }

    fun inspectDevices(): Pair<List<InspectedIosDevice>, String?> {
        val mod = module ?: return emptyList<InspectedIosDevice>() to "Backend Python no inicializado"
        return try {
            val raw = mod.callAttr("inspect_devices_json").toString()
            val json = JSONObject(raw)
            val err = if (json.isNull("error")) null else json.optString("error")
            val arr = json.optJSONArray("devices") ?: JSONArray()
            val list = buildList {
                for (i in 0 until arr.length()) {
                    val obj = arr.optJSONObject(i) ?: continue
                    add(parseDevice(obj))
                }
            }
            list to err
        } catch (t: Throwable) {
            Log.w(TAG, "inspectDevices failed", t)
            emptyList<InspectedIosDevice>() to (t.message ?: t.javaClass.simpleName)
        }
    }

    fun triggerPair(udid: String): Boolean {
        val mod = module ?: return false
        return try {
            val raw = mod.callAttr("trigger_pair_json", udid).toString()
            JSONObject(raw).optBoolean("paired", false)
        } catch (t: Throwable) {
            Log.w(TAG, "triggerPair failed", t)
            false
        }
    }

    fun startSession(udid: String, port: Int = STREAM_HTTP_PORT): Boolean {
        val mod = module ?: return false
        return try {
            val raw = mod.callAttr("start_session_json", udid, port).toString()
            JSONObject(raw).optBoolean("ok", false)
        } catch (t: Throwable) {
            Log.e(TAG, "startSession failed", t)
            false
        }
    }

    fun stopSession() {
        val mod = module ?: return
        runCatching { mod.callAttr("stop_session_json") }
    }

    fun runSelfTest(): String {
        val mod = module ?: return """{"error":"not_initialized"}"""
        return runCatching { mod.callAttr("run_self_test_json").toString() }
            .getOrElse { """{"error":"${it.message}"}""" }
    }

    fun getState(): BackendSessionState {
        val mod = module ?: return BackendSessionState("idle", "Inicializando…", null, 0, null, null)
        return try {
            val raw = mod.callAttr("get_state_json").toString()
            val obj = JSONObject(raw)
            val devObj = obj.optJSONObject("device")
            BackendSessionState(
                phase = obj.optString("phase", "idle"),
                message = obj.optString("message", ""),
                udid = if (obj.isNull("udid")) null else obj.optString("udid"),
                port = obj.optInt("port", 0),
                device = devObj?.let { parseDevice(it) },
                error = if (obj.isNull("error")) null else obj.optString("error")
            )
        } catch (t: Throwable) {
            BackendSessionState("error", t.message ?: "Error de estado", null, 0, null, t.toString())
        }
    }

    private fun parseDevice(obj: JSONObject): InspectedIosDevice {
        return InspectedIosDevice(
            udid = obj.optString("udid", ""),
            name = obj.optString("name", "iPhone"),
            model = obj.optString("model", "iPhone"),
            productType = obj.optString("product_type", ""),
            version = obj.optString("version", ""),
            paired = obj.optBoolean("paired", true),
            developerMode = obj.optBoolean("developer_mode", true),
            developerModeRevealed = obj.optBoolean("developer_mode_revealed", false),
            userspaceSupported = obj.optBoolean("userspace_supported", true)
        )
    }
}
