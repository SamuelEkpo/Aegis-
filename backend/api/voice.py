"""Voice: manual activation status + deterministic command parser
(Phase 7). Wake word NOT implemented. Approval is never granted by
voice; risk>=3 requires explicit UI confirmation."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from api.deps import CurrentUserDep, SessionDep
from core.memory import contains_secret
from core.phase7 import parse_voice_command
from db.models import AgentTask, ApprovalRequest, Notification, TaskStep
router=APIRouter(tags=["voice"])
@router.get("/status")
def voice_status(current_user:CurrentUserDep):
 return {"manual_activation":True,
  "wake_word":{"implemented":False,"phrase":"Hey Aegis","mode":"manual_keyword_spotting_via_speech_recognizer","planned":"openWakeWord/microWakeWord for always-on"},
  "offline_stt":{"implemented":True,"engine":"Android SpeechRecognizer","prefer_offline":True,"note":"Offline depends on device language pack/on-device recognizer; errors surfaced, no fake transcripts."},
  "tts":{"implemented":True,"engine":"Android TextToSpeech"},
  "command_parser":{"implemented":True,"intents":["create_task","status","approve_refused_ui_confirmation_required"],"approval_by_voice":False},
  "note":"Manual activation; no always-on wake word yet."}

class VoiceCommand(BaseModel):
    transcript: str = Field(..., min_length=1, max_length=1000)

@router.post("/command")
def voice_command(body: VoiceCommand, session: SessionDep, current_user: CurrentUserDep):
    parsed = parse_voice_command(body.transcript)
    base = {"wake_word_implemented": False, "transcript_received": True}
    if parsed["intent"] == "create_task":
        if contains_secret(body.transcript):
            raise HTTPException(422, "Transcript looks like it contains a secret; refusing to store it")
        t = AgentTask(user_id=current_user.id, title=parsed["title"],
                      description="Created from voice transcript (manual activation)",
                      status="pending", risk_level=0)
        session.add(t); session.commit(); session.refresh(t)
        session.add(TaskStep(task_id=t.id, step_number=1,
                             tool_name="get_system_status", input_data={},
                             depends_on=[], idempotency_key=f"{t.id}:1",
                             status="pending"))
        session.commit()
        return {**base, "intent": "create_task", "executed": True,
                "task_id": str(t.id), "title": t.title, "task_status": t.status,
                "note": "Task created, not run. Run it from the Tasks tab."}
    if parsed["intent"] == "status":
        tasks = session.execute(select(AgentTask).where(
            AgentTask.user_id == current_user.id)).scalars().all()
        pending_approvals = session.execute(select(ApprovalRequest).where(
            ApprovalRequest.user_id == current_user.id,
            ApprovalRequest.status == "pending")).scalars().all()
        unread = session.execute(select(Notification).where(
            Notification.user_id == current_user.id,
            Notification.read_at.is_(None))).scalars().all()
        return {**base, "intent": "status", "executed": True,
                "tasks_total": len(tasks),
                "tasks_pending": sum(1 for t in tasks if t.status == "pending"),
                "tasks_awaiting_approval": sum(1 for t in tasks if t.status == "awaiting_approval"),
                "pending_approvals": len(pending_approvals),
                "unread_notifications": len(unread),
                "execution_halted": bool(current_user.execution_halted)}
    # approve / emergency_stop / unknown: never executed by voice.
    return {**base, **parsed}
