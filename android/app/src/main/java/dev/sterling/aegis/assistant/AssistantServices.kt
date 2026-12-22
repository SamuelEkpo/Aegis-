package dev.sterling.aegis.assistant
import android.content.Intent
import android.os.Bundle
import android.service.voice.VoiceInteractionService
import android.service.voice.VoiceInteractionSession
import android.service.voice.VoiceInteractionSessionService
import android.speech.RecognitionService
import dev.sterling.aegis.MainActivity

/**
 * Default-assistant stub (honest): lets AEGIS be selected as the device assistant and
 * opens the app UI on assist. No wake word, no speech recognition, no device actions yet —
 * those are later stages behind explicit approval.
 */
class AegisVoiceInteractionService : VoiceInteractionService()

class AegisVoiceInteractionSessionService : VoiceInteractionSessionService() {
    override fun onNewSession(args: Bundle?): VoiceInteractionSession = object : VoiceInteractionSession(this) {
        override fun onHandleAssist(state: AssistState) {
            startAssistantActivity(Intent(context, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            finish()
        }
    }
}

class AegisRecognitionService : RecognitionService() {
    override fun onStartListening(recognizerIntent: Intent?, listener: Callback?) {
        // Not implemented yet: fail honestly instead of faking transcripts.
        listener?.error(android.speech.SpeechRecognizer.ERROR_CLIENT)
    }
    override fun onCancel(listener: Callback?) {}
    override fun onStopListening(listener: Callback?) {}
}
