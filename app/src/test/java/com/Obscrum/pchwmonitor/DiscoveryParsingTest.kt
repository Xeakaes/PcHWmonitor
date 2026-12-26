package com.Obscrum.pchwmonitor

import com.Obscrum.pchwmonitor.data.network.DiscoveryService
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

class DiscoveryParsingTest {

    @Test
    fun parseDiscoveryPacket_garbageJson_returnsNull() {
        // (a) Malformed JSON must not crash the parse seam; a null result lets the
        // receive loop continue to the next packet instead of ending the scan.
        val garbage = "not a discovery packet".toByteArray()
        assertNull(DiscoveryService.parseDiscoveryPacket(garbage, garbage.size, "1.2.3.4", 8765))
    }

    @Test
    fun parseDiscoveryPacket_wrongMagic_returnsNull() {
        val json = """{"magic":"NOPE","name":"pc","ip":"1.2.3.4","port":8765}""".toByteArray()
        assertNull(DiscoveryService.parseDiscoveryPacket(json, json.size, "1.2.3.4", 8765))
    }

    @Test
    fun parseDiscoveryPacket_usesSenderIp_notPacketIp() {
        // (b) The self-declared `ip` inside the packet is spoofable; the real sender
        // address must win.
        val json = """{"magic":"PCHW","name":"pc","ip":"1.2.3.4","port":9999,"version":"1.0"}""".toByteArray()
        val server = DiscoveryService.parseDiscoveryPacket(json, json.size, "9.9.9.9", 9999)
            ?: error("parseDiscoveryPacket returned null for a valid packet")
        assertEquals("9.9.9.9", server.ip)
        assertEquals("pc", server.name)
        assertEquals(9999, server.port)
        assertEquals("1.0", server.version)
    }

    @Test
    fun discoveryCollection_cappedAtMaxServers() {
        // (c) Distinct packets are capped at MAX_SERVERS (32); the accumulation step
        // is pure so it can be driven without instantiating DiscoveryService.
        val accepted = mutableListOf<DiscoveryService.DiscoveredServer>()
        repeat(33) { i ->
            val candidate = DiscoveryService.DiscoveredServer("s$i", "10.0.0.$i", 8765, "1.0")
            if (DiscoveryService.shouldAcceptDiscovered(accepted, candidate)) {
                accepted.add(candidate)
            }
        }
        assertEquals(DiscoveryService.MAX_SERVERS, accepted.size)
    }
}
