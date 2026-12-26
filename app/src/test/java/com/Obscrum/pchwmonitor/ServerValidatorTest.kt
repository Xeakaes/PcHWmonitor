package com.Obscrum.pchwmonitor

import com.Obscrum.pchwmonitor.data.ServerValidator
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ServerValidatorTest {

    @Test
    fun normalizeHostname_stripsTunnelScheme() {
        assertEquals(
            "abc.trycloudflare.com",
            ServerValidator.normalizeHostname("https://abc.trycloudflare.com"),
        )
    }

    @Test
    fun normalizeHostname_keepsHostAndPort() {
        assertEquals("host:8443", ServerValidator.normalizeHostname("host:8443"))
    }

    @Test
    fun normalizeHostname_garbageReturnsNull() {
        assertNull(ServerValidator.normalizeHostname("not a valid hostname!!"))
        assertNull(ServerValidator.normalizeHostname("https://"))
    }

    @Test
    fun normalizeHostname_blankReturnsEmpty() {
        assertEquals("", ServerValidator.normalizeHostname(""))
        assertEquals("", ServerValidator.normalizeHostname("   "))
    }
}
