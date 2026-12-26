package com.Obscrum.pchwmonitor.data.network

import com.Obscrum.pchwmonitor.data.AppError
import com.Obscrum.pchwmonitor.domain.model.SystemStatus
import com.Obscrum.pchwmonitor.domain.model.WelcomeInfo
import com.Obscrum.pchwmonitor.domain.model.WsMessage
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

object StatusParser {
    private val json = Json { ignoreUnknownKeys = true }

    fun parse(raw: String): WsMessage {
        return try {
            val type = json.parseToJsonElement(raw)
                .jsonObject["type"]?.jsonPrimitive?.contentOrNull
            when (type) {
                "welcome" -> WsMessage.Welcome(json.decodeFromString(WelcomeInfo.serializer(), raw))
                "status" -> {
                    // Old servers may send null elements inside "loads" arrays.
                    // Skip those instead of failing the whole message.
                    val fixed = json.parseToJsonElement(raw).skipNullLoads()
                    val status = json.decodeFromString(SystemStatus.serializer(), fixed.toString())
                    WsMessage.Status(status.copy(timestamp = status.timestamp * 1000L))
                }
                else -> WsMessage.ParseFailure(
                    raw,
                    "unknown message type: $type",
                    error = type?.let { AppError.UnknownMessageType(it) },
                )
            }
        } catch (e: Exception) {
            WsMessage.ParseFailure(raw, e.message ?: e.javaClass.simpleName)
        }
    }

    // Replaces null elements inside any "loads" array with nothing (skips them),
    // so [null, 5.0] becomes [5.0] rather than throwing a type-mismatch exception.
    private fun JsonElement.skipNullLoads(): JsonElement = when (this) {
        is JsonObject -> JsonObject(
            entries.map { (key, value) ->
                key to when {
                    key == "loads" && value is JsonArray -> JsonArray(
                        value
                            .filterIsInstance<JsonPrimitive>()
                            .mapNotNull { elem ->
                                val raw = elem.content?.toString()
                                if (raw == null || raw == "null") null else JsonPrimitive(raw.toFloat())
                            }
                    )
                    else -> value.skipNullLoads()
                }
            }.toMap()
        )
        is JsonArray -> JsonArray(map { (it as? JsonObject)?.skipNullLoads() ?: it })
        else -> this
    }
}
