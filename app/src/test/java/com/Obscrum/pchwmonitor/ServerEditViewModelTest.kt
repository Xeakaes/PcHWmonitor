package com.Obscrum.pchwmonitor

import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import com.Obscrum.pchwmonitor.data.IssueCode
import com.Obscrum.pchwmonitor.data.IssueSeverity
import com.Obscrum.pchwmonitor.data.ServerConfig
import com.Obscrum.pchwmonitor.data.SettingsStore
import com.Obscrum.pchwmonitor.ui.servers.ServerEditViewModel
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.File
import kotlin.io.path.createTempDirectory

@OptIn(ExperimentalCoroutinesApi::class)
class ServerEditViewModelTest {

    private class StoreHandle(
        val store: SettingsStore,
        val dataStore: DataStore<Preferences>,
        private val scope: CoroutineScope,
    ) {
        suspend fun close() {
            scope.cancel()
            scope.coroutineContext[Job]?.join()
        }
    }

    private fun store(tmpDir: File): StoreHandle {
        val scope = CoroutineScope(Dispatchers.IO)
        val dataStore: DataStore<Preferences> = PreferenceDataStoreFactory.create(
            scope = scope,
            produceFile = { File(tmpDir, "test.preferences_pb") },
        )
        return StoreHandle(SettingsStore(dataStore), dataStore, scope)
    }

    private fun tmpDir(): File = createTempDirectory().toFile()

    @Before
    fun setUp() {
        Dispatchers.setMain(UnconfinedTestDispatcher())
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    @Test
    fun editMode_prefillsFromStore_andSaveUpdatesThatRowOnly() = runTest {
        val handle = store(tmpDir())
        handle.store.addServer(ServerConfig(id = "a", name = "A", ip = "1.1.1.1", port = 9000))
        handle.store.addServer(ServerConfig(id = "b", name = "B", ip = "2.2.2.2", port = 9001))

        val vm = ServerEditViewModel(handle.store, serverId = "a")
        assertEquals("1.1.1.1", vm.ip.first { it == "1.1.1.1" })
        assertEquals("A", vm.name.value)
        assertEquals("9000", vm.port.value)
        assertFalse(vm.isNew)

        vm.ip.value = "3.3.3.3"
        assertTrue(vm.save())

        val s = handle.store.settings.first()
        assertEquals("3.3.3.3", s.servers.first { it.id == "a" }.ip)
        assertEquals("2.2.2.2", s.servers.first { it.id == "b" }.ip)
        handle.close()
    }

    @Test
    fun save_blockingIssue_returnsFalse_andWritesNothing() = runTest {
        val handle = store(tmpDir())
        val vm = ServerEditViewModel(handle.store, serverId = null)
        vm.port.first { it == "8765" }
        vm.ip.value = ""
        vm.port.value = "abc"

        assertFalse(vm.save())

        val issues = vm.issues.value
        assertTrue(issues.any { it.code == IssueCode.EMPTY_IP && it.severity == IssueSeverity.ERROR })
        assertTrue(issues.any { it.code == IssueCode.INVALID_PORT && it.severity == IssueSeverity.ERROR })
        assertTrue(handle.store.settings.first().servers.isEmpty())
        handle.close()
    }

    @Test
    fun save_corruptServersJson_returnsFalseAndSignalsSaveFailed() = runTest {
        val handle = store(tmpDir())
        val key = stringPreferencesKey("servers_json")
        handle.dataStore.edit { it[key] = "{not-json" }
        val vm = ServerEditViewModel(handle.store, serverId = null)
        vm.port.first { it == "8765" }
        vm.name.value = "PC"
        vm.ip.value = "10.0.0.1"

        assertFalse(vm.save())
        assertTrue(vm.saveFailed.value)

        // Nothing written: corrupt raw value preserved, no server added.
        assertEquals("{not-json", handle.dataStore.data.first()[key])
        assertTrue(handle.store.settings.first().servers.isEmpty())
        handle.close()
    }

    @Test
    fun save_failedThenSucceeds_resetsSaveFailed() = runTest {
        val handle = store(tmpDir())
        val key = stringPreferencesKey("servers_json")
        handle.dataStore.edit { it[key] = "{not-json" }
        val vm = ServerEditViewModel(handle.store, serverId = null)
        vm.port.first { it == "8765" }
        vm.name.value = "PC"
        vm.ip.value = "10.0.0.1"

        assertFalse(vm.save())
        assertTrue(vm.saveFailed.value)

        handle.dataStore.edit { it.remove(key) }
        assertTrue(vm.save())
        assertFalse(vm.saveFailed.value)
        handle.close()
    }

    @Test
    fun newMode_prefillsPort8765_andSavesWithGeneratedId() = runTest {
        val handle = store(tmpDir())
        val vm = ServerEditViewModel(handle.store, serverId = null)
        assertTrue(vm.isNew)
        vm.port.first { it == "8765" }

        vm.name.value = "New PC"
        vm.ip.value = "10.0.0.7"
        assertTrue(vm.save())

        val s = handle.store.settings.first()
        assertEquals(1, s.servers.size)
        val saved = s.servers.single()
        assertTrue(saved.id.isNotBlank())
        assertEquals(8765, saved.port)
        assertEquals("New PC", saved.name)
        assertEquals("10.0.0.7", saved.ip)
        handle.close()
    }

    @Test
    fun duplicateName_isWarning_only() = runTest {
        val handle = store(tmpDir())
        handle.store.addServer(ServerConfig(id = "pc1", name = "PC", ip = "192.168.1.5", port = 8765))

        val vm = ServerEditViewModel(handle.store, serverId = null)
        vm.port.first { it == "8765" }
        vm.name.value = "pc"
        vm.ip.value = "10.0.0.8"

        assertTrue(vm.save())
        assertTrue(
            vm.issues.value.any {
                it.code == IssueCode.DUPLICATE_NAME && it.severity == IssueSeverity.WARNING
            },
        )
        handle.close()
    }

    @Test
    fun blankName_defaultAssignedOnlyOnSuccessfulSave() = runTest {
        val handle = store(tmpDir())
        val vm = ServerEditViewModel(handle.store, serverId = null)
        vm.port.first { it == "8765" }
        vm.ip.value = ""

        assertFalse(vm.save("New PC"))
        assertEquals("", vm.name.value)
        assertTrue(handle.store.settings.first().servers.isEmpty())

        vm.ip.value = "10.0.0.9"
        assertTrue(vm.save("New PC"))
        assertEquals("New PC", vm.name.value)
        assertEquals("New PC", handle.store.settings.first().servers.single().name)
        handle.close()
    }

    @Test
    fun hostnamePresent_setsUseTlsTrue_onAdd() = runTest {
        val handle = store(tmpDir())
        val vm = ServerEditViewModel(handle.store, serverId = null)
        vm.port.first { it == "8765" }
        vm.name.value = "Tunnel PC"
        vm.ip.value = ""
        vm.hostname.value = " pc.example.com "
        assertTrue(vm.save())
        val saved = handle.store.settings.first().servers.single()
        assertEquals("pc.example.com", saved.hostname)
        assertTrue(saved.useTls)
        handle.close()
    }

    @Test
    fun hostnameBlank_setsUseTlsFalse_onAdd() = runTest {
        val handle = store(tmpDir())
        val vm = ServerEditViewModel(handle.store, serverId = null)
        vm.port.first { it == "8765" }
        vm.ip.value = "10.0.0.5"
        assertTrue(vm.save())
        assertFalse(handle.store.settings.first().servers.single().useTls)
        handle.close()
    }

    @Test
    fun save_whileSaving_returnsFalse_andDoesNotDuplicate() = runTest(UnconfinedTestDispatcher()) {
        val handle = store(tmpDir())
        val vm = ServerEditViewModel(handle.store, serverId = null)
        vm.ip.value = "10.0.0.9"; vm.port.value = "8765"; vm.name.value = "PC"
        val first = launch { vm.save("PC") }
        assertFalse(vm.save("PC"))
        first.join()
        assertEquals(1, handle.store.settings.first().servers.size)
    }

    @Test
    fun save_resetsIsSaving_evenWhenValidationFails() = runTest {
        val handle = store(tmpDir())
        val vm = ServerEditViewModel(handle.store, serverId = null)
        vm.port.value = "not-a-port"
        assertFalse(vm.save())
        assertFalse(vm.isSaving.value)
    }

    @Test
    fun clearingHostname_whenTlsImplied_resetsUseTls_false() = runTest {
        val handle = store(tmpDir())
        handle.store.addServer(
            ServerConfig(
                id = "a",
                name = "A",
                ip = "10.0.0.1",
                port = 9000,
                hostname = "abc.trycloudflare.com",
                useTls = true,
            ),
        )
        val vm = ServerEditViewModel(handle.store, serverId = "a")
        vm.useTls.first { it == true }
        vm.hostname.first { it == "abc.trycloudflare.com" }

        // User turns TLS off and clears the hostname: no wss:// to a plaintext server.
        vm.useTls.value = false
        vm.hostname.value = ""
        assertTrue(vm.save())

        val saved = handle.store.settings.first().servers.single { it.id == "a" }
        assertNull(saved.hostname)
        assertFalse(saved.useTls)
        handle.close()
    }

    @Test
    fun tlsOn_withoutHostname_savesIpOnlyTls() = runTest {
        val handle = store(tmpDir())
        val vm = ServerEditViewModel(handle.store, serverId = null)
        vm.port.first { it == "8765" }
        vm.name.value = "IP-only TLS"
        vm.ip.value = "10.0.0.7"
        vm.useTls.value = true

        assertTrue(vm.save())

        val saved = handle.store.settings.first().servers.single()
        assertTrue(saved.useTls)
        assertNull(saved.hostname)
        handle.close()
    }
}
