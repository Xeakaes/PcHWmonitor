package com.Obscrum.pchwmonitor.data.local

import com.Obscrum.pchwmonitor.domain.model.SystemStatus

class HistoryRepository(
    private val dao: HistoryDao,
    private val retentionMs: Long = 3_600_000L,
    private val clock: () -> Long = System::currentTimeMillis,
) : HistoryStore {
    override suspend fun record(status: SystemStatus, pcId: String) {
        if (!status.available) return
        val now = clock()
        dao.insert(
            HistorySample(
                timestamp = now,
                pcId = pcId,
                cpuTempC = status.cpu?.tempC,
                cpuUsagePct = status.cpu?.usagePct,
                gpuTempC = status.gpu?.tempC,
                gpuUsagePct = status.gpu?.usagePct,
                gpuHotspotC = status.gpu?.hotspotC,
                ramUsagePct = status.ram?.usagePct,
            ),
        )
        dao.pruneOlderThan(now - retentionMs, pcId)
    }

    override suspend fun history(start: Long, pcId: String): List<HistorySample> = dao.getBetween(start, pcId)
}
