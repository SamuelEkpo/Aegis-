import uuid
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from typing import List
from db.models import Conversation, Message
from api.schemas import MessageCreate, ConversationPublic
from api.deps import SessionDep, CurrentUserDep
router=APIRouter(tags=["assistant"])
def _pub(c,session):
    n=len(session.execute(select(Message).where(Message.conversation_id==c.id)).scalars().all())
    return {"id":str(c.id),"user_id":str(c.user_id),"title":c.title,"created_at":c.created_at,"updated_at":c.updated_at,"message_count":n}
@router.post("/chat", response_model=ConversationPublic)
def chat(message_in: MessageCreate, session: SessionDep, current_user: CurrentUserDep):
    if message_in.conversation_id:
        c=session.execute(select(Conversation).where(Conversation.id==uuid.UUID(message_in.conversation_id),Conversation.user_id==current_user.id)).scalar_one_or_none()
        if not c: raise HTTPException(404,"Conversation not found")
    else:
        c=Conversation(user_id=current_user.id,title=message_in.content[:50]); session.add(c); session.commit(); session.refresh(c)
    session.add(Message(conversation_id=c.id,role=message_in.role,content=message_in.content,provider=message_in.provider,model=message_in.model)); session.commit(); session.refresh(c)
    return _pub(c,session)
@router.get("/conversations", response_model=List[ConversationPublic])
def list_conversations(session: SessionDep, current_user: CurrentUserDep):
    return [_pub(c,session) for c in session.execute(select(Conversation).where(Conversation.user_id==current_user.id)).scalars().all()]
@router.get("/chat/{conversation_id}", response_model=ConversationPublic)
def get_conversation(conversation_id: uuid.UUID, session: SessionDep, current_user: CurrentUserDep):
    c=session.execute(select(Conversation).where(Conversation.id==conversation_id,Conversation.user_id==current_user.id)).scalar_one_or_none()
    if not c: raise HTTPException(404,"Conversation not found")
    return _pub(c,session)
