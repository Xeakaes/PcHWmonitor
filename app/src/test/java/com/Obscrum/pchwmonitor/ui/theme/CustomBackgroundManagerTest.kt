package com.Obscrum.pchwmonitor.ui.theme

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class CustomBackgroundManagerTest {

    private companion object {
        const val TARGET_PX = 2160
    }

    @Test
    fun computeInSampleSize_largeBounds_sampleAtLeastThreeAndDecodedSideWithinTwoTargets() {
        val sample = CustomBackgroundManager.computeInSampleSize(8000, 6000, TARGET_PX)
        assertTrue("sample must be >= 3, was $sample", sample >= 3)
        val twoTargets = 2 * TARGET_PX
        assertTrue("decoded width ${8000 / sample} must be <= $twoTargets", 8000 / sample <= twoTargets)
        assertTrue("decoded height ${6000 / sample} must be <= $twoTargets", 6000 / sample <= twoTargets)
    }

    @Test
    fun computeInSampleSize_smallBounds_returnsOne() {
        assertEquals(1, CustomBackgroundManager.computeInSampleSize(1000, 800, TARGET_PX))
    }

    @Test
    fun computeInSampleSize_exactlyAtTarget_returnsOne() {
        assertEquals(1, CustomBackgroundManager.computeInSampleSize(TARGET_PX, TARGET_PX, TARGET_PX))
    }

    @Test
    fun computeInSampleSize_zeroOrNegativeBounds_returnsOne() {
        assertEquals(1, CustomBackgroundManager.computeInSampleSize(0, 6000, TARGET_PX))
        assertEquals(1, CustomBackgroundManager.computeInSampleSize(8000, 0, TARGET_PX))
        assertEquals(1, CustomBackgroundManager.computeInSampleSize(-100, 6000, TARGET_PX))
    }
}
