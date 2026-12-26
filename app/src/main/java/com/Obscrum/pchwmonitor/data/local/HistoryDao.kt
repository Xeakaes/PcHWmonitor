package com.Obscrum.pchwmonitor.data.local

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query

@Dao
interface HistoryDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insert(sample: HistorySample)

    @Query("DELETE FROM history_samples WHERE timestamp < :cutoff AND pcId = :pcId")
    suspend fun pruneOlderThan(cutoff: Long, pcId: String)

    @Query("SELECT * FROM history_samples WHERE timestamp >= :start AND pcId = :pcId ORDER BY timestamp ASC")
    suspend fun getBetween(start: Long, pcId: String): List<HistorySample>

    @Query("SELECT * FROM history_samples WHERE timestamp >= :start ORDER BY timestamp ASC")
    suspend fun getBetweenAll(start: Long): List<HistorySample>
}
