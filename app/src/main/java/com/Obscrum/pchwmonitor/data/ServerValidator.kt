package com.Obscrum.pchwmonitor.data

import java.net.URI
import kotlin.runCatching

enum class ServerField { NAME, IP, PORT }

enum class IssueCode { EMPTY_IP, INVALID_PORT, DUPLICATE_NAME, INVALID_HOSTNAME }

enum class IssueSeverity { ERROR, WARNING }

data class FieldIssue(val field: ServerField, val code: IssueCode, val severity: IssueSeverity)

object ServerValidator {

    /** Normalizes a pasted/entered hostname for storage.
     *
     * Accepts a bare host ("host"), "host:port", or a pasted tunnel URL
     * ("https://abc.trycloudflare.com"). Returns `""` when cleared,
     * `null` when unparseable. A present port is preserved.
     */
    fun normalizeHostname(raw: String): String? {
        val text = raw.trim()
        if (text.isEmpty()) return ""
        val uri = runCatching {
            URI(if (text.contains("://")) text else "https://$text")
        }.getOrNull()
        val host = uri?.host ?: return null
        return if (uri.port == -1) host else "$host:${uri.port}"
    }

    fun validate(
        ip: String,
        port: Int?,
        name: String,
        hostname: String? = null,
        existingNames: List<String> = emptyList(),
    ): List<FieldIssue> {
        val issues = mutableListOf<FieldIssue>()
        if (ip.isBlank() && hostname.isNullOrBlank()) {
            issues += FieldIssue(ServerField.IP, IssueCode.EMPTY_IP, IssueSeverity.ERROR)
        }
        if (port == null || port !in 1..65535) {
            issues += FieldIssue(ServerField.PORT, IssueCode.INVALID_PORT, IssueSeverity.ERROR)
        }
        if (existingNames.any { it.trim().equals(name.trim(), ignoreCase = true) }) {
            issues += FieldIssue(ServerField.NAME, IssueCode.DUPLICATE_NAME, IssueSeverity.WARNING)
        }
        return issues
    }
}
