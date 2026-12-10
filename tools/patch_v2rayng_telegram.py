#!/usr/bin/env python3
"""Apply the Telegram reachability feature to a clean 2dust/v2rayNG checkout."""
from pathlib import Path
import sys

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()

def edit(rel: str, old: str, new: str, count: int = 1) -> None:
    path = ROOT / rel
    if not path.exists():
        raise SystemExit(f"Missing source file: {path}")
    text = path.read_text(encoding="utf-8")
    found = text.count(old)
    if found < count:
        raise SystemExit(f"Patch anchor not found in {rel}: expected at least {count}, found {found}\n---\n{old[:400]!r}")
    path.write_text(text.replace(old, new, count), encoding="utf-8")
    print(f"patched {rel}")

# Persist Telegram state separately; null means not yet checked.
edit("V2rayNG/app/src/main/java/com/v2ray/ang/dto/entities/ServerAffiliationInfo.kt",
     "data class ServerAffiliationInfo(var testDelayMillis: Long = 0L)",
     "data class ServerAffiliationInfo(\n    var testDelayMillis: Long = 0L,\n    var telegramAvailable: Boolean? = null,\n)")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/dto/entities/ServersCache.kt",
     "    val testDelayMillis: Long = 0L,\n)",
     "    val testDelayMillis: Long = 0L,\n    val telegramAvailable: Boolean? = null,\n)")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/AppConfig.kt",
     '    const val DELAY_TEST_URL2 = "https://www.google.com/generate_204"\n',
     '    const val DELAY_TEST_URL2 = "https://www.google.com/generate_204"\n    const val TELEGRAM_TEST_URL = "https://telegram.org/"\n')
edit("V2rayNG/app/src/main/java/com/v2ray/ang/dto/RealPingEvent.kt",
     "    data class Result(val guid: String, val delayMillis: Long) : RealPingEvent()",
     "    data class Result(val guid: String, val delayMillis: Long, val telegramAvailable: Boolean) : RealPingEvent()")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/dto/RealPingResult.kt",
     "    val delayMillis: Long,\n) : Serializable",
     "    val delayMillis: Long,\n    val telegramAvailable: Boolean,\n) : Serializable")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/dto/ConnectionTestResult.kt",
     "    val ipAddress: String? = null,\n) : Serializable",
     "    val ipAddress: String? = null,\n    val telegramAvailable: Boolean? = null,\n    val serverGuid: String? = null,\n) : Serializable")

edit("V2rayNG/app/src/main/java/com/v2ray/ang/handler/MmkvManager.kt",
     "    /**\n     * Clears all test delay results.\n",
     "    /** Persists Telegram reachability independently from the ordinary delay result. */\n    fun encodeServerTelegramAvailable(guid: String, available: Boolean?) {\n        if (guid.isBlank()) return\n        val aff = decodeServerAffiliationInfo(guid) ?: ServerAffiliationInfo()\n        aff.telegramAvailable = available\n        serverAffStorage.encode(guid, JsonUtil.toJson(aff))\n    }\n\n    /** Clears the Telegram status before a new batch of probes. */\n    fun clearAllTelegramResults(keys: List<String>?) {\n        keys?.forEach { key ->\n            if (key.isBlank()) return@forEach\n            val aff = decodeServerAffiliationInfo(key) ?: ServerAffiliationInfo()\n            aff.telegramAvailable = null\n            serverAffStorage.encode(key, JsonUtil.toJson(aff))\n        }\n    }\n\n    /**\n     * Clears all test delay results.\n")

# Per-profile probe worker: ordinary ping and Telegram availability run concurrently.
edit("V2rayNG/app/src/main/java/com/v2ray/ang/service/RealPingWorkerService.kt",
     "import com.v2ray.ang.core.CoreConfigManager\n",
     "import com.v2ray.ang.AppConfig\nimport com.v2ray.ang.core.CoreConfigManager\n")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/service/RealPingWorkerService.kt",
     "import kotlinx.coroutines.CancellationException\n",
     "import kotlinx.coroutines.CancellationException\nimport kotlinx.coroutines.async\nimport kotlinx.coroutines.coroutineScope\n")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/service/RealPingWorkerService.kt",
     "import com.v2ray.ang.handler.SpeedtestManager\n",
     "import com.v2ray.ang.handler.SpeedtestManager\nimport com.v2ray.ang.util.LogUtil\n")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/service/RealPingWorkerService.kt",
     "                    val result = if (onlyTcp) startTcping(guid) else startRealPing(guid)\n                    if (scope.isActive) {\n                        onEvent(RealPingEvent.Result(guid, result))\n                    }",
     "                    val (result, telegramAvailable) = coroutineScope {\n                        val delayProbe = async { if (onlyTcp) startTcping(guid) else startRealPing(guid) }\n                        val telegramProbe = async { startTelegramPing(guid) }\n                        delayProbe.await() to telegramProbe.await()\n                    }\n                    if (scope.isActive) {\n                        onEvent(RealPingEvent.Result(guid, result, telegramAvailable))\n                    }")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/service/RealPingWorkerService.kt",
     "    private fun startTcping(guid: String): Long {\n",
     "    private suspend fun startTelegramPing(guid: String): Boolean {\n        return try {\n            val config = MmkvManager.decodeServerConfig(guid) ?: return false\n            val configResult = CoreConfigManager.getV2rayConfig4Speedtest(context, guid)\n            if (!configResult.status) return false\n            RealPingExecutionLimiter.run(config.configType) {\n                CoreNativeManager.measureOutboundDelay(configResult.content, AppConfig.TELEGRAM_TEST_URL) >= 0L\n            }\n        } catch (cancelled: CancellationException) {\n            throw cancelled\n        } catch (error: Exception) {\n            LogUtil.e(AppConfig.TAG, \"Telegram probe failed for profile $guid\", error)\n            false\n        }\n    }\n\n    private fun startTcping(guid: String): Long {\n")

# Store both probe results for manual and subscription-triggered tests.
edit("V2rayNG/app/src/main/java/com/v2ray/ang/service/CoreTestService.kt",
     "                MmkvManager.encodeServerTestDelayMillis(event.guid, event.delayMillis)\n",
     "                MmkvManager.encodeServerTestDelayMillis(event.guid, event.delayMillis)\n                MmkvManager.encodeServerTelegramAvailable(event.guid, event.telegramAvailable)\n")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/service/CoreTestService.kt",
     "                    RealPingResult(event.guid, event.delayMillis),\n",
     "                    RealPingResult(event.guid, event.delayMillis, event.telegramAvailable),\n")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/service/SubscriptionUpdateService.kt",
     "            is RealPingEvent.Result -> {\n                MmkvManager.encodeServerTestDelayMillis(event.guid, event.delayMillis)\n            }",
     "            is RealPingEvent.Result -> {\n                MmkvManager.encodeServerTestDelayMillis(event.guid, event.delayMillis)\n                MmkvManager.encodeServerTelegramAvailable(event.guid, event.telegramAvailable)\n            }")

# The single-server action also runs Telegram through the already active core.
edit("V2rayNG/app/src/main/java/com/v2ray/ang/core/CoreServiceManager.kt",
     "import kotlinx.coroutines.CancellationException\n",
     "import kotlinx.coroutines.CancellationException\nimport kotlinx.coroutines.async\n")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/core/CoreServiceManager.kt",
     "        connectionTestScope.launch {\n            var time = -1L\n            var errorStr = \"\"\n",
     "        connectionTestScope.launch {\n            val serverGuid = MmkvManager.getSelectServer()\n            serverGuid?.let { MmkvManager.encodeServerTelegramAvailable(it, null) }\n            val telegramProbe = async {\n                try {\n                    coreController.measureDelay(AppConfig.TELEGRAM_TEST_URL) >= 0L\n                } catch (error: Exception) {\n                    LogUtil.e(AppConfig.TAG, \"Telegram probe failed for active profile ${serverGuid.orEmpty()}\", error)\n                    false\n                }\n            }\n            var time = -1L\n            var errorStr = \"\"\n")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/core/CoreServiceManager.kt",
     "            ensureActive()\n            val initialResult = ConnectionTestResult(\n                delayMillis = time,\n                errorMessage = errorStr,\n                country = null,\n                ipAddress = null,\n            )",
     "            ensureActive()\n            val telegramAvailable = telegramProbe.await()\n            serverGuid?.let { MmkvManager.encodeServerTelegramAvailable(it, telegramAvailable) }\n            val initialResult = ConnectionTestResult(\n                delayMillis = time,\n                errorMessage = errorStr,\n                country = null,\n                ipAddress = null,\n                telegramAvailable = telegramAvailable,\n                serverGuid = serverGuid,\n            )")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/core/CoreServiceManager.kt",
     "                    val fullResult = ConnectionTestResult(\n                        delayMillis = time,\n                        errorMessage = errorStr,\n                        country = endpoint.country,\n                        ipAddress = endpoint.ipAddress,\n                    )",
     "                    val fullResult = initialResult.copy(\n                        country = endpoint.country,\n                        ipAddress = endpoint.ipAddress,\n                    )")

# Add the checkmark immediately before the delay value.
edit("V2rayNG/app/src/main/java/com/v2ray/ang/ui/mobile/main/component/MainServerPager.kt",
     "    val testDelayMillis: Long,\n    val subscriptionBadge: String,\n",
     "    val testDelayMillis: Long,\n    val telegramAvailable: Boolean?,\n    val subscriptionBadge: String,\n")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/ui/mobile/main/component/MainServerPager.kt",
     "        testDelayMillis = server.testDelayMillis,\n        subscriptionBadge = subscriptionRemarks.firstOrNull()?.toString().orEmpty(),",
     "        testDelayMillis = server.testDelayMillis,\n        telegramAvailable = server.telegramAvailable,\n        subscriptionBadge = subscriptionRemarks.firstOrNull()?.toString().orEmpty(),")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/ui/mobile/main/component/MainServerPager.kt",
     "                Text(\n                    testResult,\n                    style = MaterialTheme.typography.bodySmall,\n                    color = if (row.testDelayMillis < 0L) colorPingRed else colorPing,\n                    maxLines = 1,\n                    overflow = TextOverflow.Ellipsis\n                )",
     "                if (row.telegramAvailable == true) {\n                    Text(\"✓\", style = MaterialTheme.typography.bodySmall.copy(fontWeight = FontWeight.Bold), color = colorPing)\n                    Spacer(modifier = Modifier.width(6.dp))\n                }\n                Text(\n                    testResult,\n                    style = MaterialTheme.typography.bodySmall,\n                    color = if (row.testDelayMillis < 0L) colorPingRed else colorPing,\n                    maxLines = 1,\n                    overflow = TextOverflow.Ellipsis\n                )")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/ui/tv/main/TvProfileGroup.kt",
     "                TvProfileTestResult(row.testDelayMillis)\n",
     "                TvProfileTestResult(row.testDelayMillis, row.telegramAvailable)\n")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/ui/tv/main/TvMainProfiles.kt",
     "internal fun TvProfileTestResult(delayMillis: Long) {\n    Text(\n        if (delayMillis == 0L) \"\" else stringResource(R.string.server_test_delay_value, delayMillis),\n        style = MaterialTheme.typography.bodySmall,\n        color = if (delayMillis < 0L) colorPingRed else colorPing,\n        maxLines = 1,\n        overflow = TextOverflow.Ellipsis\n    )\n}",
     "internal fun TvProfileTestResult(delayMillis: Long, telegramAvailable: Boolean?) {\n    Row(verticalAlignment = Alignment.CenterVertically) {\n        if (telegramAvailable == true) {\n            Text(\"✓\", style = MaterialTheme.typography.bodySmall.copy(fontWeight = FontWeight.Bold), color = colorPing)\n            Spacer(Modifier.width(6.dp))\n        }\n        Text(\n            if (delayMillis == 0L) \"\" else stringResource(R.string.server_test_delay_value, delayMillis),\n            style = MaterialTheme.typography.bodySmall,\n            color = if (delayMillis < 0L) colorPingRed else colorPing,\n            maxLines = 1,\n            overflow = TextOverflow.Ellipsis\n        )\n    }\n}")

# Keep the separate Telegram state in all loaded UI representations.
edit("V2rayNG/app/src/main/java/com/v2ray/ang/vm/MainViewModel.kt",
     "private fun applyTestDelayResults(\n    servers: List<ServersCache>,\n    updates: Map<String, Long>,\n): List<ServersCache> = servers.map { server ->\n    val delayMillis = updates[server.guid]\n    if (delayMillis == null || delayMillis == server.testDelayMillis) {\n        server\n    } else {\n        server.copy(testDelayMillis = delayMillis)\n    }\n}\n\nprivate fun applyTestDelayResultsToRows(\n    rows: List<ServerRowUiModel>,\n    updates: Map<String, Long>,\n): List<ServerRowUiModel> = rows.map { row ->\n    val delayMillis = updates[row.guid]\n    if (delayMillis == null || delayMillis == row.testDelayMillis) {\n        row\n    } else {\n        row.copy(testDelayMillis = delayMillis)\n    }\n}",
     "private fun applyTestResults(\n    servers: List<ServersCache>,\n    updates: Map<String, RealPingResult>,\n): List<ServersCache> = servers.map { server ->\n    val result = updates[server.guid] ?: return@map server\n    if (result.delayMillis == server.testDelayMillis && result.telegramAvailable == server.telegramAvailable) server\n    else server.copy(testDelayMillis = result.delayMillis, telegramAvailable = result.telegramAvailable)\n}\n\nprivate fun applyTestResultsToRows(\n    rows: List<ServerRowUiModel>,\n    updates: Map<String, RealPingResult>,\n): List<ServerRowUiModel> = rows.map { row ->\n    val result = updates[row.guid] ?: return@map row\n    if (result.delayMillis == row.testDelayMillis && result.telegramAvailable == row.telegramAvailable) row\n    else row.copy(testDelayMillis = result.delayMillis, telegramAvailable = result.telegramAvailable)\n}")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/vm/MainViewModel.kt",
     "    private val pendingTestResults = linkedMapOf<String, Long>()",
     "    private val pendingTestResults = linkedMapOf<String, RealPingResult>()")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/vm/MainViewModel.kt",
     "        pendingTestResults[result.guid] = result.delayMillis",
     "        pendingTestResults[result.guid] = result")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/vm/MainViewModel.kt",
     "                groupDataCache[request.groupId] = applyTestDelayResults(cached, drained)",
     "                groupDataCache[request.groupId] = applyTestResults(cached, drained)")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/vm/MainViewModel.kt",
     "                servers = applyTestDelayResults(current.servers, updates),\n                rows = applyTestDelayResultsToRows(current.rows, updates),",
     "                servers = applyTestResults(current.servers, updates),\n                rows = applyTestResultsToRows(current.rows, updates),")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/vm/MainViewModel.kt",
     "                testDelayMillis = affiliation?.testDelayMillis ?: 0L\n",
     "                testDelayMillis = affiliation?.testDelayMillis ?: 0L,\n                telegramAvailable = affiliation?.telegramAvailable\n")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/vm/MainViewModel.kt",
     "                servers = current.servers.map { server ->\n                    if (server.testDelayMillis == 0L) server\n                    else server.copy(testDelayMillis = 0L)\n                },\n                rows = current.rows.map { row ->\n                    if (row.testDelayMillis == 0L) row\n                    else row.copy(testDelayMillis = 0L)\n                }",
     "                servers = current.servers.map { server ->\n                    if (server.testDelayMillis == 0L && server.telegramAvailable == null) server\n                    else server.copy(testDelayMillis = 0L, telegramAvailable = null)\n                },\n                rows = current.rows.map { row ->\n                    if (row.testDelayMillis == 0L && row.telegramAvailable == null) row\n                    else row.copy(testDelayMillis = 0L, telegramAvailable = null)\n                }")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/vm/MainViewModel.kt",
     "                clearAllTestDelayResults(serverGuids)\n",
     "                clearAllTestDelayResults(serverGuids)\n                MmkvManager.clearAllTelegramResults(serverGuids)\n")
edit("V2rayNG/app/src/main/java/com/v2ray/ang/vm/MainViewModel.kt",
     "            is MainServiceEvent.MeasureDelayResult -> {\n                if (!uiState.value.isRunning) return\n                _uiState.update { it.copy(isTesting = false, status = MainStatus.ConnectionTest(event.result)) }\n            }",
     "            is MainServiceEvent.MeasureDelayResult -> {\n                if (!uiState.value.isRunning) return\n                if (event.result.serverGuid != null && event.result.telegramAvailable != null) {\n                    applySingleTelegramResult(event.result.serverGuid, event.result.telegramAvailable)\n                }\n                _uiState.update { it.copy(isTesting = false, status = MainStatus.ConnectionTest(event.result)) }\n            }")
anchor = "    private fun queueTestResult(result: RealPingResult, request: MainTestRequests.Bulk) {\n"
helper = "    private fun applySingleTelegramResult(guid: String, available: Boolean) {\n        groupUiFlows.values.forEach { groupFlow ->\n            groupFlow.update { current ->\n                current.copy(\n                    servers = current.servers.map { server -> if (server.guid == guid) server.copy(telegramAvailable = available) else server },\n                    rows = current.rows.map { row -> if (row.guid == guid) row.copy(telegramAvailable = available) else row },\n                )\n            }\n        }\n        viewModelScope.launch(ioDispatcher) {\n            cacheMutex.withLock {\n                groupDataCache.replaceAll { _, servers ->\n                    servers.map { server -> if (server.guid == guid) server.copy(telegramAvailable = available) else server }\n                }\n            }\n        }\n    }\n\n"
edit("V2rayNG/app/src/main/java/com/v2ray/ang/vm/MainViewModel.kt", anchor, helper + anchor)

# The existing ServerGroupUiState test constructs rows positionally.
edit("V2rayNG/app/src/test/java/com/v2ray/ang/ui/main/ServerGroupUiStateTest.kt",
     'ServerRowUiModel(it, profile, "", "", "", 0, "")',
     'ServerRowUiModel(it, profile, "", "", "", 0, null, "")')

# Deterministic sorting helper and regression test.
sort_source = """package com.v2ray.ang.handler

internal data class ServerTestSortEntry(
    val guid: String,
    val telegramAvailable: Boolean?,
    val delayMillis: Long,
)

internal fun sortServerTestEntries(entries: List<ServerTestSortEntry>): List<ServerTestSortEntry> =
    entries.sortedWith(
        compareByDescending<ServerTestSortEntry> { it.telegramAvailable == true }
            .thenBy { it.delayMillis.takeIf { delay -> delay > 0L } ?: Long.MAX_VALUE }
    )
"""
(ROOT / "V2rayNG/app/src/main/java/com/v2ray/ang/handler/ServerTestSort.kt").write_text(sort_source, encoding="utf-8")
test_path = ROOT / "V2rayNG/app/src/test/java/com/v2ray/ang/handler/ServerTestSortTest.kt"
test_path.parent.mkdir(parents=True, exist_ok=True)
test_path.write_text("""package com.v2ray.ang.handler

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test

class ServerTestSortTest {
    @Test
    fun telegramAvailabilityHasPriorityAndPingBreaksTies() {
        val sorted = sortServerTestEntries(
            listOf(
                ServerTestSortEntry("no-tg-fast", false, 18L),
                ServerTestSortEntry("tg-slow", true, 150L),
                ServerTestSortEntry("untested", null, 0L),
                ServerTestSortEntry("tg-fast", true, 45L),
            )
        )
        assertEquals(listOf("tg-fast", "tg-slow", "no-tg-fast", "untested"), sorted.map { it.guid })
    }
}
""", encoding="utf-8")

edit("V2rayNG/app/src/main/java/com/v2ray/ang/handler/AngConfigManager.kt",
     "        val sorted = serverList\n            .map { guid ->\n                val delay =\n                    MmkvManager.decodeServerAffiliationInfo(guid)?.testDelayMillis ?: 0L\n                guid to if (delay <= 0L) Long.MAX_VALUE else delay\n            }\n            .sortedBy { it.second }\n            .map { it.first }\n            .toMutableList()",
     "        val sorted = sortServerTestEntries(serverList.map { guid ->\n            val info = MmkvManager.decodeServerAffiliationInfo(guid)\n            ServerTestSortEntry(guid, info?.telegramAvailable, info?.testDelayMillis ?: 0L)\n        }).map { it.guid }.toMutableList()")

print("Telegram availability patch applied.")
