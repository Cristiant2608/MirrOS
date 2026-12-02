package com.mirros.android.backend

import android.util.Log
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import okio.ByteString.Companion.toByteString
import org.json.JSONArray
import org.json.JSONObject
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

data class BatteryStatus(
    val capacity: Int?,
    val charging: Boolean,
    val connected: Boolean
)

data class InstalledIosApp(
    val bundleId: String,
    val name: String,
    val version: String
)

data class MediaPauseState(
    val paused: Boolean,
    val reason: String?
)

data class ScreenDimState(
    val active: Boolean,
    val dimShortcut: String,
    val restoreShortcut: String
)

/**
 * Full HTTP + binary WebSocket (`mirros-control-v1`) client talking to the local
 * loopback MirrOS Python ScreenStreamServer (`127.0.0.1:<port>`).
 */
class MirrosApiClient(private val port: Int) {
    companion object {
        private const val TAG = "MirrosApiClient"
        private val JSON_MEDIA = "application/json; charset=utf-8".toMediaType()
        private val PNG_MEDIA = "image/png".toMediaType()
    }

    val baseUrl: String = "http://127.0.0.1:$port"

    val httpClient: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(4, TimeUnit.SECONDS)
        .readTimeout(12, TimeUnit.SECONDS)
        .writeTimeout(6, TimeUnit.SECONDS)
        .pingInterval(10, TimeUnit.SECONDS)
        .build()

    @Volatile
    private var controlSocket: WebSocket? = null
    @Volatile
    private var wsOpen = false
    private val seqCounter = AtomicInteger(1)

    fun connectControlWebSocket() {
        closeControlWebSocket()
        val req = Request.Builder()
            .url("ws://127.0.0.1:$port/control")
            .header("Sec-WebSocket-Protocol", "mirros-control-v1")
            .build()
        controlSocket = httpClient.newWebSocket(req, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                wsOpen = true
                Log.i(TAG, "Binary control WebSocket connected (mirros-control-v1)")
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                wsOpen = false
                Log.w(TAG, "Control WebSocket failure: ${t.message}")
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                wsOpen = false
            }
        })
    }

    fun closeControlWebSocket() {
        wsOpen = false
        controlSocket?.close(1000, "closed")
        controlSocket = null
    }

    /**
     * Send binary touch packet over `mirros-control-v1` (falls back to HTTP POST /touch).
     * Coordinates are unsigned 16-bit [0..65535].
     */
    fun sendTouch(contact: Boolean, x: Int, y: Int) {
        val cx = x.coerceIn(0, 65535)
        val cy = y.coerceIn(0, 65535)
        val ws = controlSocket
        if (wsOpen && ws != null) {
            val buf = ByteBuffer.allocate(10).order(ByteOrder.BIG_ENDIAN)
            buf.put(1.toByte()) // protocol v1
            buf.put(if (contact) 1.toByte() else 2.toByte())
            buf.putInt(seqCounter.getAndIncrement())
            buf.putShort(cx.toShort())
            buf.putShort(cy.toShort())
            if (ws.send(buf.array().toByteString())) {
                return
            }
        }
        // Fallback HTTP POST /touch
        val json = JSONObject()
            .put("type", if (contact) "contact" else "release")
            .put("x", cx)
            .put("y", cy)
            .toString()
        postAsync("/touch", json)
    }

    /**
     * Send USB HID keyboard usages (Usage Page 0x07) over `mirros-control-v1` WebSocket or POST /key.
     */
    fun sendKeyUsages(usages: List<Int>, detach: Boolean = false) {
        val clean = usages.filter { it in 0..255 }
        val ws = controlSocket
        if (wsOpen && ws != null) {
            val count = if (detach) 0 else clean.size
            val buf = ByteBuffer.allocate(8 + count * 2).order(ByteOrder.BIG_ENDIAN)
            buf.put(1.toByte())
            buf.put(3.toByte())
            buf.putInt(seqCounter.getAndIncrement())
            buf.put(if (detach) 1.toByte() else 0.toByte())
            buf.put(count.toByte())
            if (!detach) {
                for (u in clean) buf.putShort(u.toShort())
            }
            if (ws.send(buf.array().toByteString())) {
                return
            }
        }
        val arr = JSONArray()
        if (!detach) clean.forEach { arr.put(it) }
        val json = JSONObject().put("usages", arr).put("detach", detach).toString()
        postAsync("/key", json)
    }

    suspend fun performSwipe(
        startX: Int,
        startY: Int,
        endX: Int,
        endY: Int,
        steps: Int = 10,
        durationMs: Long = 160,
        holdMs: Long = 0
    ) = withContext(Dispatchers.IO) {
        sendTouch(true, startX, startY)
        val stepDelay = (durationMs / steps.coerceAtLeast(1)).coerceAtLeast(10L)
        for (i in 1..steps) {
            delay(stepDelay)
            val t = i.toFloat() / steps
            val x = (startX + (endX - startX) * t).toInt()
            val y = (startY + (endY - startY) * t).toInt()
            sendTouch(true, x, y)
        }
        if (holdMs > 0) delay(holdMs)
        sendTouch(false, endX, endY)
    }

    suspend fun sendButton(name: String): Boolean = withContext(Dispatchers.IO) {
        postJson("/button", JSONObject().put("name", name)) != null
    }

    suspend fun requestPli(): Boolean = withContext(Dispatchers.IO) {
        postJson("/pli", JSONObject()) != null
    }

    suspend fun triggerAppSwitcher(): Boolean = withContext(Dispatchers.IO) {
        postJson("/app-switcher", JSONObject()) != null
    }

    suspend fun wakeDevice(): Boolean = withContext(Dispatchers.IO) {
        postJson("/wake", JSONObject()) != null
    }

    suspend fun getDisplayMode(): String = withContext(Dispatchers.IO) {
        getJson("/display-mode")?.optString("mode", "dual") ?: "dual"
    }

    suspend fun setDisplayMode(mode: String): Boolean = withContext(Dispatchers.IO) {
        val resp = postJson("/display-mode", JSONObject().put("mode", mode))
        resp != null && resp.optString("status") != "error"
    }

    suspend fun getIosStyle(): String? = withContext(Dispatchers.IO) {
        getJson("/style")?.optString("style")?.takeIf { it == "light" || it == "dark" }
    }

    suspend fun setIosStyle(style: String): Boolean = withContext(Dispatchers.IO) {
        val resp = postJson("/style", JSONObject().put("style", style))
        resp?.optString("status") == "ok"
    }

    suspend fun getBattery(): BatteryStatus? = withContext(Dispatchers.IO) {
        val obj = getJson("/battery") ?: return@withContext null
        val cap = if (obj.isNull("capacity")) null else obj.optInt("capacity")
        BatteryStatus(
            capacity = cap,
            charging = obj.optBoolean("charging", false),
            connected = obj.optBoolean("connected", false)
        )
    }

    suspend fun getOrientation(): String? = withContext(Dispatchers.IO) {
        val obj = getJson("/orientation") ?: return@withContext null
        if (obj.isNull("orientation")) null else obj.optString("orientation")
    }

    suspend fun getMediaState(): MediaPauseState = withContext(Dispatchers.IO) {
        val obj = getJson("/media-state")
        MediaPauseState(
            paused = obj?.optBoolean("paused", false) ?: false,
            reason = obj?.let { if (it.isNull("reason")) null else it.optString("reason") }
        )
    }

    suspend fun setMediaPaused(paused: Boolean, exitApp: Boolean = false): Pair<Boolean, String?> =
        withContext(Dispatchers.IO) {
            val payload = JSONObject().put("paused", paused).put("exit_app", exitApp)
            val obj = postJson("/media-state", payload)
            if (obj == null) return@withContext (false to "Error de conexión")
            val ok = obj.optString("status") == "ok"
            val msg = if (ok) null else obj.optString("message", "No se pudo cambiar el estado multimedia")
            ok to msg
        }

    suspend fun fetchCameraFrame(): ByteArray? = withContext(Dispatchers.IO) {
        runCatching {
            val req = Request.Builder().url("$baseUrl/camera-frame").get().build()
            httpClient.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) null else resp.body?.bytes()
            }
        }.getOrNull()
    }

    suspend fun triggerCameraShutter(): Boolean = withContext(Dispatchers.IO) {
        postJson("/camera-shutter", JSONObject())?.optString("status") == "ok"
    }

    suspend fun listApps(): List<InstalledIosApp> = withContext(Dispatchers.IO) {
        val raw = getRaw("/apps") ?: return@withContext emptyList()
        runCatching {
            val arr = JSONArray(raw)
            buildList {
                for (i in 0 until arr.length()) {
                    val o = arr.optJSONObject(i) ?: continue
                    add(
                        InstalledIosApp(
                            bundleId = o.optString("bundle_id"),
                            name = o.optString("name"),
                            version = o.optString("version")
                        )
                    )
                }
            }
        }.getOrDefault(emptyList())
    }

    suspend fun launchApp(bundleId: String): Boolean = withContext(Dispatchers.IO) {
        postJson("/apps/launch", JSONObject().put("bundle_id", bundleId))?.optString("status") == "ok"
    }

    suspend fun readIosClipboardText(): String? = withContext(Dispatchers.IO) {
        val obj = getJson("/clipboard") ?: return@withContext null
        if (obj.isNull("text")) null else obj.optString("text")
    }

    suspend fun writeIosClipboardText(text: String): Boolean = withContext(Dispatchers.IO) {
        postJson("/clipboard", JSONObject().put("text", text))?.optBoolean("ok", false) == true
    }

    suspend fun writeIosClipboardPng(pngBytes: ByteArray): Boolean = withContext(Dispatchers.IO) {
        runCatching {
            val req = Request.Builder()
                .url("$baseUrl/clipboard/image")
                .post(pngBytes.toRequestBody(PNG_MEDIA))
                .build()
            httpClient.newCall(req).execute().use { it.isSuccessful }
        }.getOrDefault(false)
    }

    suspend fun getAccessibility(): Map<String, Boolean> = withContext(Dispatchers.IO) {
        val obj = getJson("/accessibility") ?: return@withContext emptyMap()
        mapOf(
            "reduce_motion" to obj.optBoolean("reduce_motion", false),
            "reduce_transparency" to obj.optBoolean("reduce_transparency", false),
            "increase_contrast" to obj.optBoolean("increase_contrast", false)
        )
    }

    suspend fun setAccessibility(key: String, value: Boolean): Boolean = withContext(Dispatchers.IO) {
        postJson("/accessibility/set", JSONObject().put(key, value)) != null
    }

    suspend fun triggerScreenDim(
        action: String,
        dimShortcut: String,
        restoreShortcut: String
    ): ScreenDimState? = withContext(Dispatchers.IO) {
        val payload = JSONObject()
            .put("action", action)
            .put("dimShortcut", dimShortcut)
            .put("restoreShortcut", restoreShortcut)
            .put("force", true)
        val obj = postJson("/screen-dim", payload) ?: return@withContext null
        ScreenDimState(
            active = obj.optBoolean("active", false),
            dimShortcut = obj.optString("dimShortcut", dimShortcut),
            restoreShortcut = obj.optString("restoreShortcut", restoreShortcut)
        )
    }

    suspend fun getDiagnostics(): String? = withContext(Dispatchers.IO) {
        getRaw("/diagnostics")
    }

    suspend fun endSession() = withContext(Dispatchers.IO) {
        runCatching { postJson("/session/end", JSONObject()) }
        closeControlWebSocket()
    }

    private fun postAsync(path: String, body: String) {
        val req = Request.Builder()
            .url("$baseUrl$path")
            .post(body.toRequestBody(JSON_MEDIA))
            .build()
        httpClient.newCall(req).enqueue(object : okhttp3.Callback {
            override fun onFailure(call: okhttp3.Call, e: java.io.IOException) {}
            override fun onResponse(call: okhttp3.Call, response: Response) {
                response.close()
            }
        })
    }

    private fun getRaw(path: String): String? {
        return runCatching {
            val req = Request.Builder().url("$baseUrl$path").get().build()
            httpClient.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) null else resp.body?.string()
            }
        }.getOrNull()
    }

    private fun getJson(path: String): JSONObject? {
        val raw = getRaw(path) ?: return null
        return runCatching { JSONObject(raw) }.getOrNull()
    }

    private fun postJson(path: String, json: JSONObject): JSONObject? {
        return runCatching {
            val req = Request.Builder()
                .url("$baseUrl$path")
                .post(json.toString().toRequestBody(JSON_MEDIA))
                .build()
            httpClient.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) return@use null
                val str = resp.body?.string() ?: return@use null
                if (str == "ok") JSONObject().put("status", "ok")
                else runCatching { JSONObject(str) }.getOrElse {
                    if (resp.isSuccessful) JSONObject().put("status", "ok") else null
                }
            }
        }.getOrNull()
    }
}
