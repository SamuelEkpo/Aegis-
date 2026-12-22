package dev.sterling.aegis.voice
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import java.util.Locale
/** Real Android voice. STT prefers offline/on-device; depends on device language pack.
 *  Wake: manual keyword spotting only — NOT always-on. No fake transcripts. */
interface WakeWordDetector { val implemented: Boolean; fun start(onWake: () -> Unit): Boolean; fun stop() }
interface OfflineStt { val implemented: Boolean; fun listen(onResult: (String) -> Unit, onError: (String) -> Unit): Boolean; fun stop() }
interface TextToSpeechEngine { val implemented: Boolean; fun speak(text: String): Boolean; fun shutdown() }
class AndroidStt(private val context: Context) : OfflineStt {
    override val implemented = true
    private var recognizer: SpeechRecognizer? = null
    override fun listen(onResult: (String) -> Unit, onError: (String) -> Unit): Boolean {
        if (!SpeechRecognizer.isRecognitionAvailable(context)) { onError("Speech recognition unavailable"); return false }
        recognizer?.destroy()
        recognizer = if (Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(context))
            SpeechRecognizer.createOnDeviceSpeechRecognizer(context) else SpeechRecognizer.createSpeechRecognizer(context)
        recognizer?.setRecognitionListener(object : RecognitionListener {
            override fun onResults(b: Bundle?) { val t = b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
                if (t.isNullOrBlank()) onError("No speech recognised") else onResult(t) }
            override fun onError(code: Int) = onError("Speech error $code")
            override fun onReadyForSpeech(p: Bundle?) {}; override fun onBeginningOfSpeech() {}
            override fun onRmsChanged(v: Float) {}; override fun onBufferReceived(b: ByteArray?) {}
            override fun onEndOfSpeech() {}; override fun onPartialResults(b: Bundle?) {}
            override fun onEvent(t: Int, p: Bundle?) {}
        })
        recognizer?.startListening(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true) })
        return true
    }
    override fun stop() { recognizer?.stopListening(); recognizer?.destroy(); recognizer = null }
}
class ManualKeywordWake(private val stt: AndroidStt) : WakeWordDetector {
    override val implemented = false
    override fun start(onWake: () -> Unit) = stt.listen({ if (it.lowercase().contains("aegis")) onWake() }, {})
    override fun stop() = stt.stop()
}
class AndroidTts(context: Context) : TextToSpeechEngine {
    override val implemented = true
    private var ready = false
    private val tts = TextToSpeech(context) { ready = it == TextToSpeech.SUCCESS }
    override fun speak(text: String): Boolean { if (!ready) return false
        tts.language = Locale.getDefault()
        return tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "aegis") == TextToSpeech.SUCCESS }
    override fun shutdown() { tts.stop(); tts.shutdown() }
}
