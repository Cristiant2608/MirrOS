package com.mirros.android.media

import org.junit.Assert.*
import org.junit.Test

class HevcDecoderConfigTest {
    @Test fun convertsMultipleNalsWithoutIncludingTransportHeader() {
        val frame = byteArrayOf(2, 0, 0, 0, 2, 38, 1, 0, 0, 0, 2, 40, 1, 99)
        assertTrue(HevcDecoderConfig.convertHvccToAnnexBInPlace(frame, 1, 12))
        assertArrayEquals(byteArrayOf(2, 0, 0, 0, 1, 38, 1, 0, 0, 0, 1, 40, 1, 99), frame)
    }

    @Test fun rejectsTruncatedNalWithoutPartiallyModifyingFrame() {
        val frame = byteArrayOf(0, 0, 0, 2, 38, 1, 0, 0, 0, 8, 40, 1)
        val original = frame.copyOf()
        assertFalse(HevcDecoderConfig.convertHvccToAnnexBInPlace(frame))
        assertArrayEquals(original, frame)
    }

    @Test fun rejectsTrailingBytesAndOverflowLengths() {
        assertFalse(HevcDecoderConfig.convertHvccToAnnexBInPlace(byteArrayOf(0, 0, 0, 2, 38, 1, 0)))
        assertFalse(HevcDecoderConfig.convertHvccToAnnexBInPlace(byteArrayOf(127, -1, -1, -1, 38, 1)))
        assertFalse(HevcDecoderConfig.convertHvccToAnnexBInPlace(ByteArray(4), -1, 4))
        assertFalse(HevcDecoderConfig.convertHvccToAnnexBInPlace(ByteArray(4), 1, Int.MAX_VALUE))
    }

    @Test fun acceptsExistingAnnexB() {
        val frame = byteArrayOf(0, 0, 0, 1, 38, 1)
        val original = frame.copyOf()
        assertTrue(HevcDecoderConfig.convertHvccToAnnexBInPlace(frame))
        assertArrayEquals(original, frame)
    }
}
