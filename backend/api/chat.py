import uuid
from typing import List
from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from db.models import Conversation, Message
from api.schemas import MessageCreate, ConversationPublic, ProviderHealth
from api.deps import SessionDep, CurrentUserDep
from providers import ProviderError, get_gateway

router = APIRouter(tags=["assistant"])


def _pub(c, session, result=None):
    n = len(session.execute(
        select(Message).where(Message.conversation_id == c.id)).scalars().all())
    d = {"id": str(c.id), "user_id": str(c.user_id), "title": c.title,
         "created_at": c.created_at, "updated_at": c.updated_at,
         "message_count": n, "assistant_message": None,
         "provider": None, "model": None}
    if result is not None:
        d.update(assistant_message=result.content,
                 provider=result.provider, model=result.model)
    return d


@router.get("/providers", response_model=List[ProviderHealth])
def providers(current_user: CurrentUserDep):
    return [{"provider": s.provider, "model": s.model, "status": s.status,
             "configured": s.configured} for s in get_gateway().statuses()]


@router.post("/chat", response_model=ConversationPublic)
def chat(message_in: MessageCreate, session: SessionDep, current_user: CurrentUserDep):
    if message_in.conversation_id:
        try:
            cid = uuid.UUID(message_in.conversation_id)
        except ValueError:
            raise HTTPException(404, "Conversation not found")
        c = session.execute(select(Conversation).where(
            Conversation.id == cid,
            Conversation.user_id == current_user.id)).scalar_one_or_none()
        if not c:
            raise HTTPException(404, "Conversation not found")
    else:
        c = Conversation(user_id=current_user.id, title=message_in.content[:50])
        session.add(c); session.commit(); session.refresh(c)

    history = session.execute(select(Message).where(
        Message.conversation_id == c.id).order_by(Message.created_at)).scalars().all()
    messages = [{"role": m.role, "content": m.content} for m in history]
    messages.append({"role": "user", "content": message_in.content})

    gateway = get_gateway()
    result = None
    # Explicit provider request must be honoured or fail honestly; with no
    # provider configured at all, preserve store-only behaviour (no fake reply).
    if message_in.provider or gateway.any_configured:
        try:
            result = gateway.complete(messages, preferred=message_in.provider)
        except ProviderError as e:
            raise HTTPException(502, f"Model provider unavailable: {e}")

    session.add(Message(conversation_id=c.id, role="user",
                        content=message_in.content))
    if result is not None:
        session.add(Message(conversation_id=c.id, role="assistant",
                            content=result.content, provider=result.provider,
                            model=result.model))
    session.commit(); session.refresh(c)
    return _pub(c, session, result)


@router.get("/conversations", response_model=List[ConversationPublic])
def list_conversations(session: SessionDep, current_user: CurrentUserDep):
    return [_pub(c, session) for c in session.execute(select(Conversation).where(
        Conversation.user_id == current_user.id)).scalars().all()]


@router.get("/chat/{conversation_id}", response_model=ConversationPublic)
def get_conversation(conversation_id: uuid.UUID, session: SessionDep,
                     current_user: CurrentUserDep):
    c = session.execute(select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.user_id == current_user.id)).scalar_one_or_none()
    if not c:
        raise HTTPException(404, "Conversation not found")
    return _pub(c, session)
