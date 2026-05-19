from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from backend.auth import get_current_user
from backend.database import ChatMessage, ChatSession, User, get_db
from backend.models import ChatMessageResponse, ChatRequest, ChatResponse, ChatSessionResponse
from backend.services.agents import run_agent
from backend.services.voice import transcribe_audio_bytes

router = APIRouter(prefix="/api", tags=["Chat"])


@router.post("/agent/transcribe")
async def transcribe_chat_audio(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    del current_user

    try:
        audio_bytes = await file.read()
        transcript = transcribe_audio_bytes(
            audio_bytes=audio_bytes,
            filename=file.filename or "voice_prompt.wav",
            content_type=file.content_type or "audio/wav",
        )
        return {"transcript": transcript}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/agent/chat", response_model=ChatResponse)
async def agent_chat(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not request.message or not request.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    # Check if user is admin
    is_admin = current_user.role == "admin"
    
    # For admin users, create session with "Admin:" prefix
    session_title = request.message[:100]
    if is_admin:
        session_title = f"Admin: {session_title}"

    # Get or create chat session
    if request.session_id:
        session = db.query(ChatSession).filter(
            ChatSession.id == request.session_id,
            ChatSession.user_id == current_user.id,
        ).first()
        if not session:
            raise HTTPException(status_code=404, detail="Chat session not found")
    else:
        session = ChatSession(
            user_id=current_user.id,
            title=session_title,
        )
        db.add(session)
        db.commit()
        db.refresh(session)

    # Load chat history
    history_messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.created_at)
        .all()
    )
    chat_history = [{"role": m.role, "content": m.content} for m in history_messages]

    # Save user message
    user_msg = ChatMessage(
        session_id=session.id,
        role="user",
        content=request.message,
    )
    db.add(user_msg)
    db.commit()

    # Run agentic RAG pipeline
    # Search only the current user's documents (admin searches their own uploads)
    try:
        result = run_agent(
            query=request.message,
            user_id=current_user.id,
            chat_history=chat_history,
            metadata={"is_admin": is_admin}
        )
    except Exception as e:
        result = {
            "answer": f"I encountered an error processing your request. Please try again. Error: {str(e)}",
            "sources": [],
        }

    # Save assistant message
    assistant_msg = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=result["answer"],
        sources=json.dumps(result.get("sources", [])),
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)

    sources = result.get("sources", [])

    return ChatResponse(
        session_id=session.id,
        message=ChatMessageResponse(
            id=assistant_msg.id,
            role="assistant",
            content=result["answer"],
            sources=sources,
            created_at=assistant_msg.created_at,
        ),
        sources=sources,
    )


@router.get("/chat/sessions", response_model=list[ChatSessionResponse])
async def list_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sessions = (
        db.query(ChatSession)
        .filter(ChatSession.user_id == current_user.id)
        .order_by(ChatSession.updated_at.desc())
        .all()
    )
    result = []
    for s in sessions:
        msg_count = db.query(ChatMessage).filter(ChatMessage.session_id == s.id).count()
        result.append(
            ChatSessionResponse(id=s.id, title=s.title, created_at=s.created_at, message_count=msg_count)
        )
    return result


@router.get("/chat/sessions/{session_id}/messages", response_model=list[ChatMessageResponse])
async def get_session_messages(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_id == current_user.id,
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at)
        .all()
    )
    return [
        ChatMessageResponse(
            id=m.id,
            role=m.role,
            content=m.content,
            sources=json.loads(m.sources) if m.sources else None,
            created_at=m.created_at,
        )
        for m in messages
    ]


@router.delete("/chat/sessions/{session_id}")
async def delete_session(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_id == current_user.id,
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    db.query(ChatMessage).filter(ChatMessage.session_id == session_id).delete()
    db.delete(session)
    db.commit()

    return {"message": "Session deleted"}
