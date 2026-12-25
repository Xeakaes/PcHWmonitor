package com.Obscrum.pchwmonitor

import com.Obscrum.pchwmonitor.data.AppError
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PrivateHostTest {

    private fun newController(client: FakeWsClient): MonitorController {
        return MonitorController(client, FakeHistoryStore(), CoroutineScope(Job()))
    }

    @Test
    fun rejectsSubnetLookingDomains() {
        assertFalse(MonitorController.isPrivateHost("10.0.0.1.evil.com"))
        assertFalse(MonitorController.isPrivateHost("192.168.1.1.attacker.net"))
    }

    @Test
    fun acceptsRealPrivateAddressesAndSpecialHosts() {
        assertTrue(MonitorController.isPrivateHost("10.0.0.1"))
        assertTrue(MonitorController.isPrivateHost("172.16.0.1"))
        assertTrue(MonitorController.isPrivateHost("192.168.1.1"))
        assertTrue(MonitorController.isPrivateHost("100.64.0.1"))
        assertTrue(MonitorController.isPrivateHost("127.0.0.1"))
        assertTrue(MonitorController.isPrivateHost("localhost"))
        assertTrue(MonitorController.isPrivateHost("pc.tailnet.ts.net"))
        assertTrue(MonitorController.isPrivateHost("pc.netbird.cloud"))
    }

    @Test
    fun connectRefusesPlaintextToPublicHost() {
        val client = FakeWsClient()
        val controller = newController(client)
        controller.connect("10.0.0.1", 8765, useTls = false, hostname = "evil.com")

        assertTrue(client.urls.isEmpty())
        assertEquals(AppError.AddressInvalid, controller.lastError.value)
    }

    @Test
    fun connectAllowsTlsToAnyHost() {
        val client = FakeWsClient()
        val controller = newController(client)
        controller.connect("8.8.8.8", 8765, useTls = true)

        assertEquals(listOf("wss://8.8.8.8:8765/ws"), client.urls)
        assertNull(controller.lastError.value)
    }
}
