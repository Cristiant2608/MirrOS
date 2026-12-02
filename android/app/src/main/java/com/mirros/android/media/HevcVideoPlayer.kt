package com.mirros.android.media

import android.media.MediaCodec
import android.media.MediaCodecList
import android.media.MediaFormat
import android.os.Build
import android.util.Base64
import android.util.Log
import android.view.Surface
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.io.BufferedInputStream
import java.io.DataInputStream
import java.io.EOFException
import java.nio.ByteBuffer
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

data class VideoStreamMetrics(
    val width: Int,
    val height: Int,
    val fps: Int,
    val decoderName: String,
    val isHardware: Boolean
)

/**
 * Low-latency hardware HEVC video receiver & decoder for MirrOS-Android.
 *
 * Streams raw HVCC access units from `http://127.0.0.1:<port>/stream.bin`,
 * converts them in-place to Annex-B, and decodes directly to an Android Surface
 * via hardware MediaCodec (e.g., `c2.mtk.hevc.decoder` on Galaxy Tab A9).
 */
class HevcVideoPlayer(
    private val port: Int,
    private val screenRecorder: ScreenRecorder?,
    private val onMetrics: (VideoStreamMetrics) -> Unit,
    private val onStatus: (String) -> Unit
) {
    companion object {
        private const val TAG = "HevcVideoPlayer"
        private const val MAX_PACKET_SIZE = 16 * 1024 * 1024
    }

    private val streamClient = OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(0, TimeUnit.MILLISECONDS) // infinite stream
        .build()

    private val apiClient = OkHttpClient.Builder()
        .connectTimeout(3, TimeUnit.SECONDS)
        .readTimeout(6, TimeUnit.SECONDS)
        .build()

    private val running = AtomicBoolean(false)
    @Volatile
    private var workerThread: Thread? = null
    @Volatile
    private var surface: Surface? = null
    @Volatile
    private var currentConfig: HevcParsedConfig? = null
    @Volatile
    private var activeCall: okhttp3.Call? = null
    @Volatile
    private var activeCodec: MediaCodec? = null

    fun setSurface(newSurface: Surface?) {
        val old = surface
        surface = newSurface
        if (old == newSurface || !running.get()) return
        val c = activeCodec
        if (c != null && newSurface != null && newSurface.isValid) {
            try {
                c.setOutputSurface(newSurface)
                Log.i(TAG, "Switched MediaCodec output surface seamlessly (zero frame drop)")
                return
            } catch (e: Exception) {
                Log.w(TAG, "setOutputSurface fallback to restart: ${e.message}")
            }
        }
        if (newSurface != null) {
            // Restart decode loop cleanly onto the new Surface
            restart()
        }
    }

    fun getCurrentConfig(): HevcParsedConfig? = currentConfig

    fun start() {
        if (!running.compareAndSet(false, true)) return
        workerThread = Thread({ runLoop() }, "mirros-hevc-player").apply {
            priority = Thread.MAX_PRIORITY
            isDaemon = true
            start()
        }
    }

    fun stop() {
        running.set(false)
        runCatching { activeCall?.cancel() }
        activeCall = null
        workerThread?.interrupt()
        workerThread = null
    }

    private fun restart() {
        runCatching { activeCall?.cancel() }
    }

    private fun runLoop() {
        while (running.get()) {
            val targetSurface = surface
            if (targetSurface == null || !targetSurface.isValid) {
                try {
                    Thread.sleep(100)
                } catch (_: InterruptedException) {
                    break
                }
                continue
            }

            var codec: MediaCodec? = null
            var outputThread: Thread? = null
            val codecStopped = AtomicBoolean(false)

            try {
                onStatus("Conectando flujo HEVC…")
                val cfg = fetchCodecConfig()
                if (cfg == null) {
                    Thread.sleep(400)
                    continue
                }
                currentConfig = cfg

                val (createdCodec, decName, isHw) = createHevcCodec(cfg, targetSurface)
                codec = createdCodec
                activeCodec = createdCodec
                Log.i(
                    TAG,
                    "Configured HEVC decoder=$decName hw=$isHw ${cfg.displayWidth}x${cfg.displayHeight}"
                )

                var frameCountWindow = 0
                var lastFpsTime = System.currentTimeMillis()
                var currentWidth = cfg.displayWidth
                var currentHeight = cfg.displayHeight

                onMetrics(VideoStreamMetrics(currentWidth, currentHeight, 0, decName, isHw))

                // Output drain thread renders directly to Surface with zero-copy
                outputThread = Thread({
                    val info = MediaCodec.BufferInfo()
                    while (running.get() && !codecStopped.get()) {
                        try {
                            val outIdx = createdCodec.dequeueOutputBuffer(info, 15_000L)
                            if (outIdx >= 0) {
                                createdCodec.releaseOutputBuffer(outIdx, System.nanoTime())
                                frameCountWindow++
                                val now = System.currentTimeMillis()
                                if (now - lastFpsTime >= 1000L) {
                                    val fps = (frameCountWindow * 1000L / (now - lastFpsTime).coerceAtLeast(1L)).toInt()
                                    frameCountWindow = 0
                                    lastFpsTime = now
                                    onMetrics(VideoStreamMetrics(currentWidth, currentHeight, fps, decName, isHw))
                                }
                            } else if (outIdx == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                                val fmt = createdCodec.outputFormat
                                val w = fmt.getInteger(MediaFormat.KEY_WIDTH)
                                val h = fmt.getInteger(MediaFormat.KEY_HEIGHT)
                                if (w > 0 && h > 0) {
                                    currentWidth = w
                                    currentHeight = h
                                    onMetrics(VideoStreamMetrics(currentWidth, currentHeight, 0, decName, isHw))
                                }
                            }
                        } catch (_: IllegalStateException) {
                            break
                        } catch (t: Throwable) {
                            if (!codecStopped.get()) {
                                Log.w(TAG, "Output drain error: ${t.message}")
                            }
                            break
                        }
                    }
                }, "mirros-hevc-drain").apply {
                    priority = Thread.MAX_PRIORITY
                    isDaemon = true
                    start()
                }

                // Open /stream.bin
                val req = Request.Builder()
                    .url("http://127.0.0.1:$port/stream.bin")
                    .header("Cache-Control", "no-store")
                    .build()
                val call = streamClient.newCall(req)
                activeCall = call

                call.execute().use { resp ->
                    if (!resp.isSuccessful || resp.body == null) {
                        throw IllegalStateException("HTTP ${resp.code} en /stream.bin")
                    }
                    onStatus("Video HEVC activo")
                    val dis = DataInputStream(BufferedInputStream(resp.body!!.byteStream(), 256 * 1024))
                    var activeCfg: HevcParsedConfig = cfg
                    var gotKeyframe = false
                    var lastPliMs = 0L
                    var ptsUs = 0L
                    var reusableBuf = ByteArray(512 * 1024)

                    while (running.get() && surface == targetSurface) {
                        val packetLen = try {
                            dis.readInt()
                        } catch (_: EOFException) {
                            break
                        }
                        if (packetLen <= 0 || packetLen > MAX_PACKET_SIZE) {
                            throw IllegalStateException("Longitud de paquete HEVC inválida: $packetLen")
                        }
                        if (reusableBuf.size < packetLen) {
                            reusableBuf = ByteArray(packetLen)
                        }
                        dis.readFully(reusableBuf, 0, packetLen)

                        val packetType = reusableBuf[0].toInt() and 0xFF
                        val payloadOffset = 1
                        val payloadLen = packetLen - 1
                        if (payloadLen <= 0) continue

                        val isKey = packetType == 0 || packetType == 2
                        if (packetType == 2 && gotKeyframe) {
                            // Refresh SPS/PPS config in-place without tearing down /stream.bin
                            val latest = fetchCodecConfig()
                            if (latest != null) {
                                val dimsChanged = latest.codedWidth != activeCfg.codedWidth ||
                                    latest.codedHeight != activeCfg.codedHeight
                                activeCfg = latest
                                currentConfig = latest
                                if (dimsChanged) {
                                    Log.i(TAG, "HEVC resolution changed to ${latest.displayWidth}x${latest.displayHeight}, reconfiguring")
                                    break
                                }
                            }
                        }
                        if (!gotKeyframe) {
                            if (!isKey) {
                                val now = System.currentTimeMillis()
                                if (now - lastPliMs > 800L) {
                                    lastPliMs = now
                                    requestPliAsync()
                                }
                                continue
                            }
                            gotKeyframe = true
                        }

                        check(HevcDecoderConfig.convertHvccToAnnexBInPlace(reusableBuf, payloadOffset, payloadLen)) {
                            "Paquete HEVC truncado o inválido"
                        }

                        // Tee to ScreenRecorder if active
                        if (screenRecorder?.isRecording == true) {
                            screenRecorder.writeVideoFrame(reusableBuf, payloadOffset, payloadLen, isKey)
                        }

                        // Never silently drop a delta/keyframe: wait briefly for an input buffer
                        var inIdx = -1
                        var attempts = 0
                        while (inIdx < 0 && running.get() && surface == targetSurface && attempts < 20) {
                            inIdx = createdCodec.dequeueInputBuffer(20_000L)
                            attempts++
                        }
                        if (inIdx >= 0) {
                            val inBuf = createdCodec.getInputBuffer(inIdx)
                            if (inBuf != null) {
                                inBuf.clear()
                                // On keyframes, prepend Annex-B VPS+SPS+PPS so MediaCodec recovers seamlessly in-place
                                if (isKey) {
                                    val csd = activeCfg.annexBCsd
                                    if (inBuf.capacity() >= csd.size + payloadLen) {
                                        inBuf.put(csd)
                                        inBuf.put(reusableBuf, payloadOffset, payloadLen)
                                        createdCodec.queueInputBuffer(
                                            inIdx,
                                            0,
                                            csd.size + payloadLen,
                                            ptsUs,
                                            MediaCodec.BUFFER_FLAG_KEY_FRAME
                                        )
                                    } else {
                                        inBuf.put(reusableBuf, payloadOffset, payloadLen)
                                        createdCodec.queueInputBuffer(
                                            inIdx,
                                            0,
                                            payloadLen,
                                            ptsUs,
                                            MediaCodec.BUFFER_FLAG_KEY_FRAME
                                        )
                                    }
                                } else {
                                    if (inBuf.capacity() >= payloadLen) {
                                        inBuf.put(reusableBuf, payloadOffset, payloadLen)
                                        createdCodec.queueInputBuffer(inIdx, 0, payloadLen, ptsUs, 0)
                                    } else {
                                        createdCodec.queueInputBuffer(inIdx, 0, 0, ptsUs, 0)
                                    }
                                }
                                ptsUs += 16_666L
                            }
                        }
                    }
                }
            } catch (t: Throwable) {
                if (running.get()) {
                    Log.w(TAG, "HEVC stream loop retry: ${t.message}")
                    onStatus("Reconectando video…")
                }
            } finally {
                codecStopped.set(true)
                activeCodec = null
                runCatching { codec?.stop() }
                runCatching { codec?.release() }
                outputThread?.interrupt()
                runCatching { outputThread?.join(300) }
                activeCall = null
            }

            if (running.get()) {
                try {
                    Thread.sleep(350)
                } catch (_: InterruptedException) {
                    break
                }
            }
        }
    }

    private fun fetchCodecConfig(): HevcParsedConfig? {
        return runCatching {
            val req = Request.Builder()
                .url("http://127.0.0.1:$port/codec")
                .header("Cache-Control", "no-store")
                .build()
            apiClient.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) return null
                val body = resp.body?.string() ?: return null
                val obj = JSONObject(body)
                val descB64 = obj.optString("description", "")
                if (descB64.isEmpty()) return null
                val hvcc = Base64.decode(descB64, Base64.DEFAULT)
                HevcDecoderConfig.parseHvcc(hvcc)
            }
        }.getOrNull()
    }

    private fun requestPliAsync() {
        val req = Request.Builder()
            .url("http://127.0.0.1:$port/pli")
            .post("{}".toRequestBody())
            .build()
        apiClient.newCall(req).enqueue(object : okhttp3.Callback {
            override fun onFailure(call: okhttp3.Call, e: java.io.IOException) {}
            override fun onResponse(call: okhttp3.Call, response: okhttp3.Response) {
                response.close()
            }
        })
    }

    private fun createHevcCodec(cfg: HevcParsedConfig, surface: Surface): Triple<MediaCodec, String, Boolean> {
        val codecList = MediaCodecList(MediaCodecList.REGULAR_CODECS)
        var hwName: String? = null
        var swName: String? = null

        for (info in codecList.codecInfos) {
            if (info.isEncoder) continue
            if (!info.supportedTypes.any { it.equals(MediaFormat.MIMETYPE_VIDEO_HEVC, ignoreCase = true) }) continue
            val name = info.name
            if (name.contains("secure", ignoreCase = true)) continue
            val isHw = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                info.isHardwareAccelerated
            } else {
                !name.startsWith("OMX.google.") && !name.startsWith("c2.android.")
            }
            if (isHw && hwName == null) hwName = name
            if (!isHw && swName == null) swName = name
        }

        val chosen = hwName ?: swName
        val isHardware = hwName != null

        val format = MediaFormat.createVideoFormat(
            MediaFormat.MIMETYPE_VIDEO_HEVC,
            cfg.codedWidth,
            cfg.codedHeight
        ).apply {
            setByteBuffer("csd-0", ByteBuffer.wrap(cfg.annexBCsd))
            setInteger(MediaFormat.KEY_MAX_INPUT_SIZE, 4 * 1024 * 1024)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                setInteger(MediaFormat.KEY_LOW_LATENCY, 1)
            }
            setInteger(MediaFormat.KEY_OPERATING_RATE, 120)
            setInteger(MediaFormat.KEY_PRIORITY, 0) // real-time priority
        }

        val codec = if (chosen != null) {
            MediaCodec.createByCodecName(chosen)
        } else {
            MediaCodec.createDecoderByType(MediaFormat.MIMETYPE_VIDEO_HEVC)
        }
        codec.configure(format, surface, null, 0)
        codec.start()
        return Triple(codec, chosen ?: "video/hevc", isHardware)
    }
}
