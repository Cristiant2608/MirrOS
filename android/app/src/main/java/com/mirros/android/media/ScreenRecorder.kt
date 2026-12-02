package com.mirros.android.media

import android.content.ContentValues
import android.content.Context
import android.media.MediaCodec
import android.media.MediaFormat
import android.media.MediaMuxer
import android.os.Build
import android.os.Environment
import android.os.ParcelFileDescriptor
import android.provider.MediaStore
import android.util.Log
import java.io.File
import java.nio.ByteBuffer
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Zero-re-encoding MP4 screen recorder: tees the live HEVC Annex-B frames directly
 * into Android's MediaMuxer and saves to Movies/MirrOS/ via MediaStore.
 */
class ScreenRecorder(private val context: Context) {
    companion object {
        private const val TAG = "ScreenRecorder"
    }

    private val lock = Any()
    private var muxer: MediaMuxer? = null
    private var pfd: ParcelFileDescriptor? = null
    private var mediaUri: android.net.Uri? = null
    private var outputFile: File? = null
    private var videoTrackIndex = -1
    private var started = false
    private var awaitingKeyframe = true
    private var startTimeUs = 0L
    private var startedAtMs = 0L
    private var bytesWritten = 0L

    @Volatile
    var isRecording: Boolean = false
        private set

    fun start(width: Int, height: Int, annexBCsd: ByteArray): Boolean = synchronized(lock) {
        if (isRecording) return true
        val stamp = SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(Date())
        val fileName = "MirrOS-$stamp.mp4"

        return try {
            val newMuxer = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                val values = ContentValues().apply {
                    put(MediaStore.Video.Media.DISPLAY_NAME, fileName)
                    put(MediaStore.Video.Media.MIME_TYPE, "video/mp4")
                    put(MediaStore.Video.Media.RELATIVE_PATH, Environment.DIRECTORY_MOVIES + "/MirrOS")
                    put(MediaStore.Video.Media.IS_PENDING, 1)
                }
                val uri = context.contentResolver.insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, values)
                    ?: return false
                mediaUri = uri
                val fd = context.contentResolver.openFileDescriptor(uri, "rw")
                    ?: throw IllegalStateException("No se pudo abrir el archivo de grabación")
                pfd = fd
                MediaMuxer(fd.fileDescriptor, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
            } else {
                val dir = File(
                    Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MOVIES),
                    "MirrOS"
                ).apply { mkdirs() }
                val file = File(dir, fileName)
                outputFile = file
                MediaMuxer(file.absolutePath, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
            }
            // Own the muxer before addTrack/start, which may fail on unsupported codecs.
            muxer = newMuxer

            val format = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_HEVC, width, height).apply {
                setByteBuffer("csd-0", ByteBuffer.wrap(annexBCsd))
            }
            videoTrackIndex = newMuxer.addTrack(format)
            newMuxer.start()
            started = true
            awaitingKeyframe = true
            startTimeUs = 0L
            startedAtMs = System.currentTimeMillis()
            bytesWritten = 0L
            isRecording = true
            Log.i(TAG, "Recording started: $fileName (${width}x${height})")
            true
        } catch (t: Throwable) {
            Log.e(TAG, "Failed starting screen recording", t)
            cleanupLocked(deletePending = true)
            false
        }
    }

    fun writeVideoFrame(annexBFrame: ByteArray, offset: Int, length: Int, isKeyFrame: Boolean) {
        synchronized(lock) {
            if (!started || muxer == null || videoTrackIndex < 0) return
            if (awaitingKeyframe) {
                if (!isKeyFrame) return
                awaitingKeyframe = false
                startTimeUs = System.nanoTime() / 1000L
            }
            val ptsUs = (System.nanoTime() / 1000L - startTimeUs).coerceAtLeast(0L)
            val info = MediaCodec.BufferInfo().apply {
                this.offset = offset
                this.size = length
                this.presentationTimeUs = ptsUs
                this.flags = if (isKeyFrame) MediaCodec.BUFFER_FLAG_KEY_FRAME else 0
            }
            try {
                muxer?.writeSampleData(videoTrackIndex, ByteBuffer.wrap(annexBFrame), info)
                bytesWritten += length
            } catch (t: Throwable) {
                Log.w(TAG, "writeSampleData failed: ${t.message}")
            }
        }
    }

    fun getDurationSeconds(): Long {
        if (!isRecording) return 0L
        return ((System.currentTimeMillis() - startedAtMs) / 1000L).coerceAtLeast(0L)
    }

    fun getBytesWritten(): Long = bytesWritten

    fun stop(): String? = synchronized(lock) {
        if (!isRecording) return null
        val hasSamples = bytesWritten > 0
        val savedName = if (hasSamples) mediaUri?.toString() ?: outputFile?.absolutePath else null
        cleanupLocked(deletePending = !hasSamples)
        Log.i(TAG, "Recording stopped: $savedName ($bytesWritten bytes)")
        savedName
    }

    private fun cleanupLocked(deletePending: Boolean) {
        isRecording = false
        started = false
        videoTrackIndex = -1
        runCatching { muxer?.stop() }
        runCatching { muxer?.release() }
        muxer = null

        runCatching { pfd?.close() }
        pfd = null

        val uri = mediaUri
        mediaUri = null
        val file = outputFile
        outputFile = null
        if (deletePending) runCatching { file?.delete() }
        if (uri != null && Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            if (deletePending) {
                runCatching { context.contentResolver.delete(uri, null, null) }
            } else {
                val values = ContentValues().apply {
                    put(MediaStore.Video.Media.IS_PENDING, 0)
                }
                runCatching { context.contentResolver.update(uri, values, null, null) }
            }
        }
    }
}
