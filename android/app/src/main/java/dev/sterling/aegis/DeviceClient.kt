package dev.sterling.aegis

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

/**
 * Phase 6 device ecosystem client (Galaxy A32).
 *
 * Pairing: the owner creates a single-use code in the web PWA Devices
 * tab; this client redeems it once and receives a device credential.
 * The credential must be stored via SecureTokenStore (Keystore-backed)
 * by the caller and sent as X-Device-Credential. Only the sha256 of
 * the install fingerprint leaves the phone.
 *
 * Commands are a closed server allowlist (notify/status/sync/open_app
 * request). There is deliberately no shell and no accessibility
 * automation here; open_app is a request the UI may honour with a
 * normal intent after the owner confirmed it server-side.
 *
 * NOT compiled in the Phase 6 environment (no JDK/Android SDK); this
 * is statically reviewed against backend/api/devices.py only. Build
 * with Android Studio / gradle wrapper as in android/README.md.
 */
fun fingerprintHash(installId: String): String {
    val digest = MessageDigest.getInstance("SHA-256")
        .digest("aegis-device-fp:$installId".toByteArray(Charsets.UTF_8))
    return digest.joinToString("") { "%02x".format(it) }
}

data class PairedDevice(val deviceId: String, val credential: String)

class DeviceClient(private val baseUrl: String) {
    init { require(validBaseUrl(baseUrl)) { "Backend must use HTTPS (cleartext dev loopback only)" } }

    private suspend fun request(
        path: String, method: String, body: JSONObject?,
        credential: String? = null,
    ): JSONObject = withContext(Dispatchers.IO) {
        val conn = (URL(baseUrl.trimEnd('/') + path).openConnection() as HttpURLConnection).apply {
            requestMethod = method; connectTimeout = 15_000; readTimeout = 60_000
            setRequestProperty("Content-Type", "application/json")
            credential?.let { setRequestProperty("X-Device-Credential", it) }
            if (body != null) doOutput = true
        }
        if (body != null) conn.outputStream.use { it.write(body.toString().toByteArray()) }
        val text = (if (conn.responseCode in 200..299) conn.inputStream else conn.errorStream)
            ?.bufferedReader()?.readText().orEmpty()
        if (conn.responseCode !in 200..299) {
            throw IllegalStateException("HTTP ${conn.responseCode}: ${text.take(200)}")
        }
        if (text.isBlank()) JSONObject() else JSONObject(text)
    }

    /** Redeem a pairing code shown in the PWA. Returns the credential
     *  exactly once -- persist it in SecureTokenStore immediately. */
    suspend fun redeemPairingCode(
        code: String, deviceName: String, installId: String,
    ): PairedDevice {
        val body = JSONObject()
            .put("code", code.trim())
            .put("device_name", deviceName)
            .put("platform", "android")
            .put("fingerprint_hash", fingerprintHash(installId))
        val r = request("/api/v1/devices/pairing/redeem", "POST", body)
        return PairedDevice(
            deviceId = r.getJSONObject("device").getString("id"),
            credential = r.getString("device_credential"),
        )
    }

    suspend fun heartbeat(
        credential: String, appVersion: String, batteryPercent: Int?,
    ): JSONObject {
        val body = JSONObject().put("app_version", appVersion)
        batteryPercent?.let { body.put("battery_percent", it) }
        return request("/api/v1/devices/me/heartbeat", "POST", body, credential)
    }

    /** Poll queued allowlisted commands. Empty + halted=true means the
     *  owner's emergency stop is blocking dispatch. */
    suspend fun pollCommands(credential: String): Pair<Boolean, JSONArray> {
        val r = request("/api/v1/devices/me/commands", "GET", null, credential)
        return r.optBoolean("halted", false) to r.optJSONArray("commands")
            ?: JSONArray()
    }

    suspend fun ackCommand(
        credential: String, commandId: String, completed: Boolean,
        result: JSONObject? = null, error: String? = null,
    ): JSONObject {
        val body = JSONObject()
            .put("status", if (completed) "completed" else "failed")
        result?.let { body.put("result", it) }
        error?.let { body.put("error", it) }
        return request(
            "/api/v1/devices/me/commands/$commandId/ack", "POST", body, credential,
        )
    }
}
