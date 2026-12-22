package dev.sterling.aegis
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

data class Token(val accessToken: String, val refreshToken: String)
data class ChatReply(val assistantMessage: String?, val provider: String?, val model: String?)

/** Real backend client. Endpoints match backend/app/main.py prefixes. No mocks. */
class ApiClient(private val baseUrl: String, private val token: () -> String?) {
    init { val u = URL(baseUrl); require(u.protocol == "https" || u.host in setOf("10.0.2.2","127.0.0.1","localhost")) { "Backend must use HTTPS (cleartext dev loopback only)" } }
    private suspend fun post(path: String, body: JSONObject, auth: Boolean = true): JSONObject =
        withContext(Dispatchers.IO) {
            val conn = (URL(baseUrl.trimEnd('/') + path).openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"; connectTimeout = 15_000; readTimeout = 60_000
                setRequestProperty("Content-Type", "application/json")
                if (auth) token()?.let { setRequestProperty("Authorization", "Bearer $it") }
                doOutput = true
            }
            conn.outputStream.use { it.write(body.toString().toByteArray()) }
            val text = (if (conn.responseCode in 200..299) conn.inputStream else conn.errorStream)
                ?.bufferedReader()?.readText().orEmpty()
            if (conn.responseCode !in 200..299) throw IllegalStateException("HTTP ${conn.responseCode}: ${text.take(200)}")
            if (text.isBlank()) JSONObject() else JSONObject(text)
        }

    suspend fun login(email: String, password: String): Token =
        post("/api/v1/auth/login", JSONObject().put("email", email).put("password", password), auth = false)
            .let { Token(it.getString("access_token"), it.optString("refresh_token")) }

    suspend fun register(email: String, password: String, displayName: String): Token =
        post("/api/v1/auth/register", JSONObject().put("email", email).put("password", password)
            .put("display_name", displayName), auth = false)
            .let { Token(it.getString("access_token"), it.optString("refresh_token")) }

    suspend fun revoke() { post("/api/v1/auth/revoke", JSONObject()) }

    suspend fun chat(content: String, conversationId: String? = null): ChatReply {
        val body = JSONObject().put("content", content)
        conversationId?.let { body.put("conversation_id", it) }
        val r = post("/api/v1/assistant/chat", body)
        return ChatReply(r.optString("assistant_message").ifBlank { null },
            r.optString("provider").ifBlank { null }, r.optString("model").ifBlank { null })
    }
}
