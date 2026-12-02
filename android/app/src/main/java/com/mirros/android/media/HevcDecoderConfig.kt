package com.mirros.android.media

import java.io.ByteArrayOutputStream

data class HevcParsedConfig(
    val annexBCsd: ByteArray,
    val codedWidth: Int,
    val codedHeight: Int,
    val displayWidth: Int,
    val displayHeight: Int
)

/**
 * Port of MirrOS `hevc_dimensions.js` + ISO/IEC 14496-15 hvcC -> Annex-B CSD extractor
 * and zero-copy HVCC -> Annex-B frame converter for Android MediaCodec.
 */
object HevcDecoderConfig {

    fun parseHvcc(hvcc: ByteArray): HevcParsedConfig {
        require(hvcc.size >= 23 && (hvcc[0].toInt() and 0xFF) == 1) {
            "Invalid HEVC hvcC configuration"
        }
        val numArrays = hvcc[22].toInt() and 0xFF
        var offset = 23
        val csdOut = ByteArrayOutputStream()
        var spsNal: ByteArray? = null

        for (a in 0 until numArrays) {
            require(offset + 3 <= hvcc.size) { "Truncated HEVC array" }
            val nalType = hvcc[offset++].toInt() and 0x3F
            val numNalus = ((hvcc[offset++].toInt() and 0xFF) shl 8) or (hvcc[offset++].toInt() and 0xFF)
            for (u in 0 until numNalus) {
                require(offset + 2 <= hvcc.size) { "Truncated HEVC NAL length" }
                val size = ((hvcc[offset++].toInt() and 0xFF) shl 8) or (hvcc[offset++].toInt() and 0xFF)
                require(offset + size <= hvcc.size) { "Truncated HEVC NAL payload" }
                val nal = hvcc.copyOfRange(offset, offset + size)
                offset += size

                // Write Annex-B start code + NAL unit (VPS=32, SPS=33, PPS=34)
                if (nalType == 32 || nalType == 33 || nalType == 34) {
                    csdOut.write(0)
                    csdOut.write(0)
                    csdOut.write(0)
                    csdOut.write(1)
                    csdOut.write(nal)
                }
                if (nalType == 33 && spsNal == null) {
                    spsNal = nal
                }
            }
        }

        val dims = spsNal?.let { runCatching { parseSpsDimensions(it) }.getOrNull() }
            ?: intArrayOf(1170, 2532, 1170, 2532)

        return HevcParsedConfig(
            annexBCsd = csdOut.toByteArray(),
            codedWidth = dims[0],
            codedHeight = dims[1],
            displayWidth = dims[2],
            displayHeight = dims[3]
        )
    }

    /**
     * Converts a 4-byte big-endian HVCC length-prefixed access unit into Annex-B
     * (`00 00 00 01`) IN-PLACE with zero extra heap allocations.
     */
    fun convertHvccToAnnexBInPlace(data: ByteArray, offset: Int = 0, length: Int = data.size - offset): Boolean {
        if (offset < 0 || length < 4 || offset > data.size - length) return false
        if (data[offset] == 0.toByte() && data[offset + 1] == 0.toByte() &&
            (data[offset + 2] == 1.toByte() ||
                (data[offset + 2] == 0.toByte() && data[offset + 3] == 1.toByte()))) return true
        var pos = offset
        val end = offset + length
        // Validate the whole access unit before overwriting any length fields.
        while (pos + 4 <= end) {
            val nalLen = ((data[pos].toInt() and 0xFF) shl 24) or
                ((data[pos + 1].toInt() and 0xFF) shl 16) or
                ((data[pos + 2].toInt() and 0xFF) shl 8) or
                (data[pos + 3].toInt() and 0xFF)

            if (nalLen <= 0 || nalLen > end - pos - 4) return false
            pos += 4 + nalLen
        }
        if (pos != end) return false
        pos = offset
        while (pos < end) {
            val nalLen = ((data[pos].toInt() and 0xFF) shl 24) or
                ((data[pos + 1].toInt() and 0xFF) shl 16) or
                ((data[pos + 2].toInt() and 0xFF) shl 8) or
                (data[pos + 3].toInt() and 0xFF)
            data[pos] = 0
            data[pos + 1] = 0
            data[pos + 2] = 0
            data[pos + 3] = 1
            pos += 4 + nalLen
        }
        return true
    }

    private fun parseSpsDimensions(nal: ByteArray): IntArray {
        val rbsp = ByteArrayOutputStream(nal.size)
        for (i in 2 until nal.size) {
            if (i >= 4 &&
                (nal[i].toInt() and 0xFF) == 3 &&
                nal[i - 1].toInt() == 0 &&
                nal[i - 2].toInt() == 0
            ) {
                continue
            }
            rbsp.write(nal[i].toInt() and 0xFF)
        }
        val bytes = rbsp.toByteArray()
        var bit = 0

        fun read(count: Int): Int {
            var value = 0
            for (i in 0 until count) {
                val b = (bytes[bit ushr 3].toInt() ushr (7 - (bit and 7))) and 1
                value = (value shl 1) or b
                bit++
            }
            return value
        }

        fun skip(count: Int) {
            bit += count
        }

        fun ue(): Int {
            var zeros = 0
            while (read(1) == 0) {
                zeros++
                if (zeros > 30) throw IllegalArgumentException("Invalid HEVC Exp-Golomb")
            }
            return ((1 shl zeros) - 1) + if (zeros > 0) read(zeros) else 0
        }

        skip(4) // sps_video_parameter_set_id
        val layers = read(3)
        skip(1) // sps_temporal_id_nesting_flag
        skip(96) // general profile_tier_level

        val profiles = BooleanArray(layers)
        val levels = BooleanArray(layers)
        for (i in 0 until layers) {
            profiles[i] = read(1) != 0
            levels[i] = read(1) != 0
        }
        if (layers > 0) skip((8 - layers) * 2)
        for (i in 0 until layers) {
            if (profiles[i]) skip(88)
            if (levels[i]) skip(8)
        }

        ue() // sps_seq_parameter_set_id
        val chroma = ue()
        val separate = if (chroma == 3) read(1) else 0
        val codedWidth = ue()
        val codedHeight = ue()
        var left = 0
        var right = 0
        var top = 0
        var bottom = 0
        if (read(1) != 0) {
            left = ue()
            right = ue()
            top = ue()
            bottom = ue()
        }
        val subWidth = if (separate == 0 && (chroma == 1 || chroma == 2)) 2 else 1
        val subHeight = if (separate == 0 && chroma == 1) 2 else 1
        val displayWidth = (codedWidth - (left + right) * subWidth).coerceAtLeast(2)
        val displayHeight = (codedHeight - (top + bottom) * subHeight).coerceAtLeast(2)
        return intArrayOf(codedWidth, codedHeight, displayWidth, displayHeight)
    }
}
