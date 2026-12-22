package dev.sterling.aegis
import android.content.Context
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.animation.core.*
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import dev.sterling.aegis.voice.AndroidStt
import dev.sterling.aegis.voice.AndroidTts
import androidx.compose.ui.platform.LocalContext
import android.app.Activity
import androidx.credentials.CredentialManager
import androidx.credentials.GetCredentialRequest
import com.google.android.libraries.identity.googleid.GetGoogleIdOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential

private val Navy = Color(0xFF050914); private val Cyan = Color(0xFF22D3EE); private val Violet = Color(0xFF8B5CF6)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val prefs = getSharedPreferences("aegis", Context.MODE_PRIVATE)
        val secure = SecureTokenStore(this)
        prefs.edit().remove("token").apply() // migrate: drop any plaintext token
        setContent {
            MaterialTheme(colorScheme = darkColorScheme(background = Navy, primary = Cyan)) {
                AegisApp(prefs.getString("api_base", BuildConfig.API_BASE) ?: BuildConfig.API_BASE,
                    runCatching { secure.load() }.getOrNull(),
                    onSave = { base, token -> prefs.edit().putString("api_base", base).apply(); secure.save(token) })
            }
        }
    }
}

@Composable
fun Orb(state: OrbState) {
    val t = rememberInfiniteTransition(label = "orb")
    val pulse by t.animateFloat(0.92f, 1.08f, infiniteRepeatable(tween(if (state == OrbState.THINKING) 600 else 1800), RepeatMode.Reverse), label = "pulse")
    val color = when (state) { OrbState.ERROR -> Color.Red; OrbState.OFFLINE -> Color.Gray; OrbState.SUCCESS -> Color.Green; else -> Cyan }
    Canvas(Modifier.size(180.dp)) {
        val r = size.minDimension / 2 * pulse
        drawCircle(Brush.radialGradient(listOf(color.copy(alpha = .9f), Violet.copy(alpha = .55f), Color.Transparent), center, r), r, center)
        drawCircle(color.copy(alpha = .25f), r * .62f, center)
        drawCircle(Color.White.copy(alpha = .8f), r * .10f, Offset(center.x - r * .25f, center.y - r * .3f))
    }
}

@Composable
fun AegisApp(initialBase: String, initialToken: String?, onSave: (String, String?) -> Unit) {
    var base by remember { mutableStateOf(initialBase) }
    var token by remember { mutableStateOf(initialToken) }
    var input by remember { mutableStateOf("") }; var log by remember { mutableStateOf(listOf<String>()) }
    var busy by remember { mutableStateOf(false) }; var error by remember { mutableStateOf(false) }
    var listening by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val ctx = LocalContext.current
    val stt = remember { runCatching { AndroidStt(ctx) }.getOrNull() }; val tts = remember { runCatching { AndroidTts(ctx) }.getOrNull() }
    val api = remember(base, token) { ApiClient(base) { token } }
    fun run(block: suspend () -> Unit) { scope.launch { busy = true; error = false
        try { block() } catch (e: Throwable) { error = true; log = log + "Error: ${e.message}" }; busy = false } }

    Column(Modifier.fillMaxSize().background(Navy).padding(20.dp).verticalScroll(rememberScrollState()),
        horizontalAlignment = Alignment.CenterHorizontally) {
        Text("AEGIS", color = Color.White, style = MaterialTheme.typography.headlineLarge)
        Text("Autonomous Executive & General Intelligence System", color = Color.LightGray)
        Spacer(Modifier.height(16.dp))
        Orb(orbStateFor(token != null, busy, listening, error, online = true))
        Text(if (listening) "Listening… (manual activation)" else "Tap Activate — no wake word yet", color = Color.LightGray)
        // Manual activation only in this shell; wake word is a later, opt-in stage.
        Button(onClick = { if (listening) { stt?.stop(); listening = false } else if (stt == null) { log = log + "Voice: unavailable on this device" } else { listening = stt.listen({ spoken -> listening = false; input = spoken }, { err -> listening = false; log = log + "Voice: $err" }) } }) { Text(if (listening) "Stop" else "Activate AEGIS") }
        Spacer(Modifier.height(16.dp))
        OutlinedTextField(base, { base = it; onSave(it, token) }, label = { Text("Backend API base URL") }, modifier = Modifier.fillMaxWidth())
        if (token == null) {
            // Single Google sign-in (Credential Manager). GOOGLE_CLIENT_ID is the
            // web OAuth client ID, used as serverClientId; backend verifies the ID token.
            Button(enabled = !busy, onClick = { run {
                if (BuildConfig.GOOGLE_CLIENT_ID.isBlank()) throw IllegalStateException("Google sign-in not configured: set aegis.googleClientId in local.properties (web client ID)")
                val option = GetGoogleIdOption.Builder()
                    .setFilterByAuthorizedAccounts(false)
                    .setServerClientId(BuildConfig.GOOGLE_CLIENT_ID)
                    .build()
                val result = CredentialManager.create(ctx).getCredential(
                    ctx as Activity, GetCredentialRequest(listOf(option)))
                val idToken = GoogleIdTokenCredential.createFrom(result.credential.data).idToken
                val t = api.google(idToken); token = t.accessToken; onSave(base, token); log = log + "Signed in with Google."
            } }) { Text("Continue with Google") }
            if (BuildConfig.GOOGLE_CLIENT_ID.isBlank()) Text("Google sign-in not configured yet.", color = Color.LightGray)
            log.forEach { Text(it, color = Color.White, modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp)) }
        } else {
            log.forEach { Text(it, color = Color.White, modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp)) }
            OutlinedTextField(input, { input = it }, label = { Text("Ask AEGIS") }, modifier = Modifier.fillMaxWidth())
            Row {
                Button(enabled = !busy && input.isNotBlank(), onClick = { val msg = input; input = ""; log = log + "You: $msg"
                    run { val r = api.chat(msg); val reply = r.assistantMessage ?: "(stored — no provider configured on backend)"; log = log + "AEGIS: $reply"; r.assistantMessage?.let { tts?.speak(it) } } }) { Text("Send") }
                Spacer(Modifier.width(8.dp))
                OutlinedButton(onClick = { run { api.revoke(); token = null; onSave(base, null) } }) { Text("Sign out") }
            }
        }
        if (busy) CircularProgressIndicator(color = Cyan)
    }
}
