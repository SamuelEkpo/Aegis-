"""Voice status: Android SpeechRecognizer (offline-preferred) + Android TTS implemented in app; always-on wake not implemented."""
from fastapi import APIRouter
from api.deps import CurrentUserDep
router=APIRouter(tags=["voice"])
@router.get("/status")
def voice_status(current_user:CurrentUserDep):
 return {"manual_activation":True,
  "wake_word":{"implemented":False,"phrase":"Hey Aegis","mode":"manual_keyword_spotting_via_speech_recognizer","planned":"openWakeWord/microWakeWord for always-on"},
  "offline_stt":{"implemented":True,"engine":"Android SpeechRecognizer","prefer_offline":True,"note":"Offline depends on device language pack/on-device recognizer; errors surfaced, no fake transcripts."},
  "tts":{"implemented":True,"engine":"Android TextToSpeech"},
  "note":"Manual activation; no always-on wake word yet."}
