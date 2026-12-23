import json
import uuid
from typing import List

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from db.models import Conversation, Message, ProviderUsage
from api.schemas import (MessageCreate, ConversationPublic, ProviderHealth,
                         ProviderUsageSummary)
from api.deps import SessionDep, CurrentUserDep
from providers import ProviderError, get_gateway

router = APIRouter(tags=["assistant"])


def _pub(c, session, result=None):
    n = session.execute(select(func.count(Message.id)).where(
        Message.conversation_id == c.id)).scalar_one()
    d = {"id": str(c.id), "user_id": str(c.user_id), "title": c.title,
         "created_at": c.created_at, "updated_at": c.updated_at,
         "message_count": n, "assistant_message": None,
         "provider": None, "model": None, "tool_calls": [], "usage": None}
    if result is not None:
        d.update(assistant_message=result.content or None,
                 provider=result.provider, model=result.model,
                 tool_calls=[{"id": t.id, "name": t.name,
                              "arguments": t.arguments}
                             for t in result.tool_calls],
                 usage={"prompt_tokens": result.usage.prompt_tokens,
                        "completion_tokens": result.usage.completion_tokens,
                        "total_tokens": result.usage.total_tokens,
                        "latency_ms": result.latency_ms,
                        "estimated_cost_usd": result.estimated_cost_usd})
    return d


def _record_usage(session, user_id, provider, model, usage, latency_ms,
                  cost, streamed=False):
    session.add(ProviderUsage(
        user_id=user_id, provider=provider, model=model,
        prompt_tokens=usage.prompt_tokens,
        completion_tokens=usage.completion_tokens,
        total_tokens=usage.total_tokens, latency_ms=latency_ms,
        estimated_cost_usd=cost, streamed=streamed))


def _conversation(session, message_in, current_user):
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
        return c
    c = Conversation(user_id=current_user.id, title=message_in.content[:50])
    session.add(c)
    session.commit()
    session.refresh(c)
    return c


def _history(session, c, message_in):
    history = list(reversed(session.execute(select(Message).where(
        Message.conversation_id == c.id).order_by(Message.created_at.desc())
        .limit(200)).scalars().all()))
    messages = [{"role": m.role, "content": m.content} for m in history]
    messages.append({"role": "user", "content": message_in.content})
    return messages


@router.get("/providers", response_model=List[ProviderHealth])
def providers(current_user: CurrentUserDep):
    return [{"provider": s.provider, "model": s.model, "status": s.status,
             "configured": s.configured, "latency_ms": s.avg_latency_ms,
             "health": s.health,
             "consecutive_failures": s.consecutive_failures,
             "capabilities": {
                 "streaming": s.capabilities.streaming,
                 "tool_calls": s.capabilities.tool_calls,
                 "context_window_tokens": s.capabilities.context_window_tokens}}
            for s in get_gateway().statuses()]


@router.get("/providers/usage", response_model=List[ProviderUsageSummary])
def provider_usage(session: SessionDep, current_user: CurrentUserDep):
    """Caller's own usage totals per provider/model. Owner-scoped."""
    rows = session.execute(
        select(ProviderUsage.provider, ProviderUsage.model,
               func.count(ProviderUsage.id),
               func.sum(ProviderUsage.prompt_tokens),
               func.sum(ProviderUsage.completion_tokens),
               func.sum(ProviderUsage.total_tokens),
               func.sum(ProviderUsage.estimated_cost_usd))
        .where(ProviderUsage.user_id == current_user.id)
        .group_by(ProviderUsage.provider, ProviderUsage.model)).all()
    return [{"provider": r[0], "model": r[1], "requests": r[2],
             "prompt_tokens": r[3], "completion_tokens": r[4],
             "total_tokens": r[5], "estimated_cost_usd": r[6]} for r in rows]


@router.post("/chat", response_model=ConversationPublic)
def chat(message_in: MessageCreate, session: SessionDep, current_user: CurrentUserDep):
    c = _conversation(session, message_in, current_user)
    messages = _history(session, c, message_in)
    gateway = get_gateway()
    result = None
    # Explicit provider request must be honoured or fail honestly; with no
    # provider configured at all, preserve store-only behaviour (no fake reply).
    if message_in.provider or gateway.any_configured:
        try:
            result = gateway.complete(messages, preferred=message_in.provider,
                                      tools=message_in.tools)
        except ProviderError as e:
            raise HTTPException(502, f"Model provider unavailable: {e}")
    session.add(Message(conversation_id=c.id, role="user",
                        content=message_in.content))
    if result is not None:
        if result.content:
            session.add(Message(conversation_id=c.id, role="assistant",
                                content=result.content, provider=result.provider,
                                model=result.model))
        _record_usage(session, current_user.id, result.provider, result.model,
                      result.usage, result.latency_ms, result.estimated_cost_usd)
    session.commit()
    session.refresh(c)
    return _pub(c, session, result)


@router.post("/chat/stream")
def chat_stream(message_in: MessageCreate, session: SessionDep,
                current_user: CurrentUserDep):
    """SSE stream: delta events, then done (persisted) or error/stored.

    Persistence happens after the stream completes, in the same session;
    a mid-stream provider failure emits an error event and stores only
    the user message (no partial assistant reply is saved as complete).
    """
    c = _conversation(session, message_in, current_user)
    messages = _history(session, c, message_in)
    gateway = get_gateway()
    user_id, conversation_id = current_user.id, c.id

    def events():
        def ev(kind, **data):
            return f"data: {json.dumps({'type': kind, **data})}\n\n"
        if not message_in.provider and not gateway.any_configured:
            session.add(Message(conversation_id=conversation_id, role="user",
                                content=message_in.content))
            session.commit()
            yield ev("stored", conversation_id=str(conversation_id),
                     detail="No model provider configured; message stored.")
            return
        parts, provider, model, usage = [], None, None, None
        try:
            for chunk in gateway.stream(messages, preferred=message_in.provider,
                                        tools=message_in.tools):
                provider, model = chunk.provider, chunk.model
                if chunk.usage.total_tokens is not None:
                    usage = chunk.usage
                if chunk.delta:
                    parts.append(chunk.delta)
                    yield ev("delta", content=chunk.delta,
                             provider=provider, model=model)
                for t in chunk.tool_calls:
                    yield ev("tool_call", id=t.id, name=t.name,
                             arguments=t.arguments)
        except ProviderError as e:
            session.add(Message(conversation_id=conversation_id, role="user",
                                content=message_in.content))
            session.commit()
            yield ev("error", detail=f"Model provider unavailable: {e}")
            return
        content = "".join(parts).strip()
        session.add(Message(conversation_id=conversation_id, role="user",
                            content=message_in.content))
        if content:
            session.add(Message(conversation_id=conversation_id, role="assistant",
                                content=content, provider=provider, model=model))
        from providers import Usage
        _record_usage(session, user_id, provider, model, usage or Usage(),
                      None, None, streamed=True)
        session.commit()
        yield ev("done", conversation_id=str(conversation_id),
                 provider=provider, model=model)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


@router.get("/conversations", response_model=List[ConversationPublic])
def list_conversations(session: SessionDep, current_user: CurrentUserDep,
                       limit: int = Query(50, ge=1, le=200),
                       offset: int = Query(0, ge=0, le=100000)):
    return [_pub(c, session) for c in session.execute(select(Conversation).where(
        Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc()).limit(limit).offset(offset)).scalars().all()]


@router.get("/chat/{conversation_id}", response_model=ConversationPublic)
def get_conversation(conversation_id: uuid.UUID, session: SessionDep,
                     current_user: CurrentUserDep):
    c = session.execute(select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.user_id == current_user.id)).scalar_one_or_none()
    if not c:
        raise HTTPException(404, "Conversation not found")
    return _pub(c, session)
