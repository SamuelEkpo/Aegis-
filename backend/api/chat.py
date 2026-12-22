# Chat router — conversation turn, persisted
import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from typing import Optional, List

from db import get_session
from db.models import User, Conversation, Message
from api.schemas import (
    ConversationCreate,
    ConversationPublic,
    MessageCreate,
    MessagePublic,
    UserPublic,
    Token,
)


router = APIRouter(prefix="/api/v1/assistant", tags=["assistant"])


@router.post("/chat")
def chat(
    message_in: MessageCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
):
    """Process a conversation turn and persist it."""
    # Create or find conversation
    # If conversation_id is provided, use it; otherwise create new
    conversation_id = message_in.conversation_id

    if conversation_id:
        # Verify conversation belongs to user
        stmt = select(Conversation).where(
            Conversation.id == conversation_id, Conversation.user_id == current_user.id
        )
        conversation = session.execute(stmt).scalar_one_or_none()
        if not conversation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found",
            )
    else:
        # Create new conversation
        conversation = Conversation(user_id=current_user.id, title=message_in.content[:50] if message_in.content else None)
        session.add(conversation)
        session.commit()
        session.refresh(conversation)
        conversation_id = conversation.id

    # Persist the message
    msg = Message(
        conversation_id=conversation_id,
        role=message_in.role,
        content=message_in.content,
        provider=message_in.provider,
        model=message_in.model,
    )
    session.add(msg)
    session.commit()
    session.refresh(msg)

    # Return conversation summary with message count
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at)
    )
    messages = session.execute(stmt).scalars().all()

    return {
        "id": str(conversation.id),
        "user_id": str(conversation.user_id),
        "title": conversation.title,
        "created_at": conversation.created_at,
        "updated_at": conversation.updated_at,
        "message_count": len(messages),
    }


@router.get("/conversations")
def list_conversations(
    session: SessionDep,
    current_user: CurrentUserDep,
) -> dict:
    """List conversations for the authenticated user only."""
    stmt = select(Conversation).where(Conversation.user_id == current_user.id)
    conversations = session.execute(stmt).scalars().all()
    result = []
    for c in conversations:
        # Count messages
        msg_stmt = select(Message).where(Message.conversation_id == c.id)
        msg_count = len(session.execute(msg_stmt).scalars().all())
        result.append(
            {
                "id": str(c.id),
                "user_id": str(c.user_id),
                "title": c.title,
                "created_at": c.created_at,
                "updated_at": c.updated_at,
                "message_count": msg_count,
            }
        )
    return result