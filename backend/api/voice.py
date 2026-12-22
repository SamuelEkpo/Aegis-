"""Offline voice: honest status only. No wake word/STT/TTS implemented yet."""
from fastapi import APIRouter
from api.deps import CurrentUserDep
router=APIRouter(tags=["voice"])
@router.get("/status")
def voice_status(current_user:CurrentUserDep):
    return {"manual_activation":True,"wake_word":{"implemented":False,"phrase":"Hey Aegis","planned":"openWakeWord/microWakeWord"},
     "offline_stt":{"implemented":False,"planned":"Vosk/sherpa-onnx after A32 benchmark"},
     "tts":{"implemented":False,"planned":"Android TTS"},"note":"Interfaces/stubs only; no fake transcripts."}
