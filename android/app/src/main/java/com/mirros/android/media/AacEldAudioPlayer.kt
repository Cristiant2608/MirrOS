package com.mirros.android.media

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.media.MediaCodec
import android.media.MediaCodecInfo
import android.media.MediaFormat
import android.util.Log
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.BufferedInputStream
import java.io.DataInputStream
import java.io.EOFException
import java.nio.ByteBuffer
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Native Android AAC-ELD audio player for MirrOS-Android.
 *
 * Consumes raw length-prefixed Apple AAC-ELD access units from `http://127.0.0.1:<port>/audio.bin`,
 * decodes them using Android's native `c2.android.aac.decoder` (AAC-ELD profile 39, 48 kHz stereo,
 * 480 samples/frame, ASC `F8 E6 50 00`), and plays via low-latency AudioTrack.
 */
class AacEldAudioPlayer(
    private val port: Int,
    private val onStatus: (String) -> Unit
) {
    companion object {
        private const val TAG = "AacEldAudioPlayer"
        private const val SAMPLE_RATE = 48000
        private const val CHANNELS = 2
        // ELDSpecificConfig for 48 kHz stereo, 480 samples/frame (frameLengthFlag=1)
        private val AAC_ELD_CSD = byteArrayOf(0xF8.toByte(), 0xE6.toByte(), 0x50, 0x00)
        private const val MAX_AU_SIZE = 65536
    }

    private val streamClient = OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(0, TimeUnit.MILLISECONDS)
        .build()

    private val running = AtomicBoolean(false)
    @Volatile
    private var workerThread: Thread? = null
    @Volatile
    private var activeCall: okhttp3.Call? = null
    @Volatile
    private var audioTrack: AudioTrack? = null
    @Volatile
    private var currentVolume: Float = 0.85f

    fun setVolume(volume: Float) {
        currentVolume = volume.coerceIn(0f, 1f)
        runCatching { audioTrack?.setVolume(currentVolume) }
    }

    fun start() {
        if (!running.compareAndSet(false, true)) return
        workerThread = Thread({ runLoop() }, "mirros-aac-eld-audio").apply {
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

    private fun runLoop() {
        while (running.get()) {
            var codec: MediaCodec? = null
            var track: AudioTrack? = null
            var drainThread: Thread? = null
            val stopped = AtomicBoolean(false)

            try {
                onStatus("Conectando audio USB…")
                val minBuf = AudioTrack.getMinBufferSize(
                    SAMPLE_RATE,
                    AudioFormat.CHANNEL_OUT_STEREO,
                    AudioFormat.ENCODING_PCM_16BIT
                ).coerceAtLeast(3840)

                val newTrack = AudioTrack.Builder()
                    .setAudioAttributes(
                        AudioAttributes.Builder()
                            .setUsage(AudioAttributes.USAGE_MEDIA)
                            .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                            .build()
                    )
                    .setAudioFormat(
                        AudioFormat.Builder()
                            .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                            .setSampleRate(SAMPLE_RATE)
                            .setChannelMask(AudioFormat.CHANNEL_OUT_STEREO)
                            .build()
                    )
                    .setTransferMode(AudioTrack.MODE_STREAM)
                    .setBufferSizeInBytes(minBuf * 2)
                    .setPerformanceMode(AudioTrack.PERFORMANCE_MODE_LOW_LATENCY)
                    .build()
                newTrack.setVolume(currentVolume)
                newTrack.play()
                track = newTrack
                audioTrack = newTrack

                val newCodec = createAacEldDecoder()
                codec = newCodec

                drainThread = Thread({
                    val info = MediaCodec.BufferInfo()
                    var pcmBuf = ByteArray(8192)
                    var announced = false
                    while (running.get() && !stopped.get()) {
                        try {
                            val outIdx = newCodec.dequeueOutputBuffer(info, 25_000L)
                            if (outIdx >= 0) {
                                val outBuf = newCodec.getOutputBuffer(outIdx)
                                if (outBuf != null && info.size > 0) {
                                    if (pcmBuf.size < info.size) pcmBuf = ByteArray(info.size)
                                    outBuf.position(info.offset)
                                    outBuf.limit(info.offset + info.size)
                                    outBuf.get(pcmBuf, 0, info.size)
                                    newTrack.write(pcmBuf, 0, info.size, AudioTrack.WRITE_BLOCKING)
                                    if (!announced) {
                                        announced = true
                                        onStatus("Reproduciendo en Android")
                                    }
                                }
                                newCodec.releaseOutputBuffer(outIdx, false)
                            }
                        } catch (_: IllegalStateException) {
                            break
                        } catch (t: Throwable) {
                            if (!stopped.get()) Log.w(TAG, "Audio drain error: ${t.message}")
                            break
                        }
                    }
                }, "mirros-aac-eld-drain").apply {
                    priority = Thread.MAX_PRIORITY
                    isDaemon = true
                    start()
                }

                val req = Request.Builder()
                    .url("http://127.0.0.1:$port/audio.bin")
                    .header("Cache-Control", "no-store")
                    .build()
                val call = streamClient.newCall(req)
                activeCall = call

                call.execute().use { resp ->
                    if (!resp.isSuccessful || resp.body == null) {
                        throw IllegalStateException("HTTP ${resp.code} en /audio.bin")
                    }
                    onStatus("Esperando audio del iPhone")
                    val dis = DataInputStream(BufferedInputStream(resp.body!!.byteStream(), 32 * 1024))
                    var auBuf = ByteArray(4096)
                    var ptsUs = 0L

                    while (running.get()) {
                        val len = try {
                            dis.readInt()
                        } catch (_: EOFException) {
                            break
                        }
                        if (len <= 0 || len > MAX_AU_SIZE) {
                            throw IllegalStateException("Paquete de audio inválido: $len")
                        }
                        if (auBuf.size < len) auBuf = ByteArray(len)
                        dis.readFully(auBuf, 0, len)

                        val inIdx = newCodec.dequeueInputBuffer(30_000L)
                        if (inIdx >= 0) {
                            val inBuf = newCodec.getInputBuffer(inIdx)
                            if (inBuf != null) {
                                inBuf.clear()
                                inBuf.put(auBuf, 0, len)
                                newCodec.queueInputBuffer(inIdx, 0, len, ptsUs, 0)
                                ptsUs += 10_000L // 480 samples @ 48kHz = 10ms
                            }
                        }
                    }
                }
            } catch (t: Throwable) {
                if (running.get()) {
                    Log.w(TAG, "Audio loop retry: ${t.message}")
                    onStatus("Reconectando audio…")
                }
            } finally {
                stopped.set(true)
                runCatching { codec?.stop() }
                runCatching { codec?.release() }
                drainThread?.interrupt()
                runCatching { drainThread?.join(250) }
                runCatching { track?.stop() }
                runCatching { track?.release() }
                audioTrack = null
                activeCall = null
            }

            if (running.get()) {
                try {
                    Thread.sleep(750)
                } catch (_: InterruptedException) {
                    break
                }
            }
        }
    }

    private fun createAacEldDecoder(): MediaCodec {
        val format = MediaFormat.createAudioFormat(
            MediaFormat.MIMETYPE_AUDIO_AAC,
            SAMPLE_RATE,
            CHANNELS
        ).apply {
            setInteger(MediaFormat.KEY_AAC_PROFILE, MediaCodecInfo.CodecProfileLevel.AACObjectELD)
            setInteger(MediaFormat.KEY_IS_ADTS, 0)
            setByteBuffer("csd-0", ByteBuffer.wrap(AAC_ELD_CSD))
            setInteger(MediaFormat.KEY_MAX_INPUT_SIZE, 16384)
        }
        val codec = MediaCodec.createDecoderByType(MediaFormat.MIMETYPE_AUDIO_AAC)
        codec.configure(format, null, null, 0)
        codec.start()
        return codec
    }
}
