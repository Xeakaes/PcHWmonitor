package com.Obscrum.pchwmonitor

import com.Obscrum.pchwmonitor.data.local.HistoryDao
import com.Obscrum.pchwmonitor.data.local.HistoryRepository
import com.Obscrum.pchwmonitor.data.local.HistorySample
import com.Obscrum.pchwmonitor.domain.model.CpuInfo
import com.Obscrum.pchwmonitor.domain.model.SystemStatus
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class FakeHistoryDao : HistoryDao {
    val rows = mutableListOf<HistorySample>()
    val pruned = mutableListOf<Long>()

    // Mirrors Room OnConflictStrategy.REPLACE on the (pcId, timestamp) primary key:
    // an insert whose key already exists replaces the existing row instead of throwing.
    override suspend fun insert(sample: HistorySample) {
        rows.removeAll { it.timestamp == sample.timestamp && it.pcId == sample.pcId }
        rows.add(sample)
    }

    // Prune is scoped to the writing PC so other PCs' rows are never touched.
    override suspend fun pruneOlderThan(cutoff: Long, pcId: String) {
        pruned.add(cutoff)
        rows.removeAll { it.timestamp < cutoff && it.pcId == pcId }
    }

    override suspend fun getBetween(start: Long, pcId: String): List<HistorySample> =
        rows.filter { it.timestamp >= start && it.pcId == pcId }.sortedBy { it.timestamp }

    override suspend fun getBetweenAll(start: Long): List<HistorySample> =
        rows.filter { it.timestamp >= start }.sortedBy { it.timestamp }
}

class HistoryRepositoryTest {

    private fun status(timestamp: Long, available: Boolean = true) = SystemStatus(
        timestamp = timestamp,
        available = available,
        cpu = CpuInfo(tempC = 50f + timestamp / 1000f),
    )

    @Test
    fun recordsOnlyAvailableStatuses() = runTest {
        val dao = FakeHistoryDao()
        val repo = HistoryRepository(dao, clock = { 1_000_000L })
        repo.record(status(1_000_000L))
        repo.record(status(2_000_000L, available = false))
        assertEquals(1, dao.rows.size)
        assertEquals(1_000_000L, dao.rows[0].timestamp)
    }

    @Test
    fun prunesOlderThanRetentionOnRecord() = runTest {
        val dao = FakeHistoryDao()
        var now = 1_000_000L
        val repo = HistoryRepository(dao, retentionMs = 3_600_000L, clock = { now })
        repo.record(status(1_000_000L))
        now = 2_000_000L
        repo.record(status(2_000_000L))
        now = 5_000_000L
        repo.record(status(5_000_000L))
        assertTrue(dao.pruned.isNotEmpty())
        assertEquals(5_000_000L - 3_600_000L, dao.pruned.last())
        assertEquals(2, dao.rows.size)
    }

    @Test
    fun historyFiltersByStart() = runTest {
        val dao = FakeHistoryDao()
        var now = 100L
        val repo = HistoryRepository(dao, clock = { now })
        repo.record(status(100L))
        now = 200L
        repo.record(status(200L))
        now = 300L
        repo.record(status(300L))
        val result = repo.history(start = 200L)
        assertEquals(listOf(200L, 300L), result.map { it.timestamp })
    }

    // (a) Single injected clock: a PC-behind timestamp is written with the phone clock,
    //     so a phone-clock query finds the sample (and pruning stays consistent).
    @Test
    fun singleClock_pcBehindPhone_writtenWithPhoneClock_andFoundByPhoneQuery() = runTest {
        val dao = FakeHistoryDao()
        val phoneNow = 1_700_000_000_000L
        val pcBehind = phoneNow - 2 * 60 * 60 * 1000 // PC clock 2 h behind phone
        val repo = HistoryRepository(dao, clock = { phoneNow })
        repo.record(status(timestamp = pcBehind, available = true), pcId = "pc1")
        assertEquals(phoneNow, dao.rows[0].timestamp)
        val found = repo.history(start = phoneNow - 3_600_000L, pcId = "pc1")
        assertEquals(1, found.size)
        assertEquals(phoneNow, found[0].timestamp)
    }

    // (b) Two inserts with the same (pcId, timestamp) key: the second replaces, no exception.
    @Test
    fun sameTimestamp_insertReplaces_noException() = runTest {
        val dao = FakeHistoryDao()
        val repo = HistoryRepository(dao, clock = { 1_000_000L })
        repo.record(status(1_000_000L), pcId = "pc1")
        repo.record(status(1_000_000L).copy(cpu = CpuInfo(tempC = 99f)), pcId = "pc1")
        assertEquals(1, dao.rows.size)
        assertEquals(99f, dao.rows[0].cpuTempC ?: -1f, 0.001f)
    }

    // (c) Pruning is scoped to pcId: pruning PC A never deletes PC B's rows.
    @Test
    fun pruneScopedToPcId_otherPcRowsKept() = runTest {
        val dao = FakeHistoryDao()
        var now = 1_000_000L
        val repo = HistoryRepository(dao, retentionMs = 3_600_000L, clock = { now })
        repo.record(status(1_000_000L), pcId = "pcA")
        repo.record(status(1_000_000L), pcId = "pcB")
        now = 5_000_000L
        repo.record(status(5_000_000L), pcId = "pcA")
        assertEquals(2, dao.rows.size)
        assertTrue(dao.rows.any { it.pcId == "pcB" && it.timestamp == 1_000_000L })
        assertTrue(dao.rows.all { it.pcId != "pcA" || it.timestamp == 5_000_000L })
    }
}
