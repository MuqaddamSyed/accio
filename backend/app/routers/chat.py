"""Genie chat endpoints (streaming SSE and synchronous JSON)."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ChatMessage, ChatSession, User
from app.schemas import ChatRequest, ChatResponse
from app.security import get_current_user
from app.services import agent
from app.services.simulator import event_bus

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("/stream")
async def chat_stream(
    payload: ChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    async def event_generator():
        async for evt in agent.run_genie_turn_stream(
            db,
            user,
            message=payload.message,
            session_id=payload.session_id,
            confirmed_high_value=payload.confirmed_high_value,
            weather_hint=payload.weather_hint,
            local_hour=payload.local_hour,
        ):
            if evt.get("type") == "done" and evt.get("active_order"):
                event_bus.publish(evt["active_order"])
            yield f"data: {json.dumps(evt)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("", response_model=ChatResponse)
async def chat_sync(
    payload: ChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatResponse:
    final_evt: dict[str, Any] = {}
    async for evt in agent.run_genie_turn_stream(
        db,
        user,
        message=payload.message,
        session_id=payload.session_id,
        confirmed_high_value=payload.confirmed_high_value,
        weather_hint=payload.weather_hint,
        local_hour=payload.local_hour,
    ):
        if evt.get("type") == "done":
            final_evt = evt
            if evt.get("active_order"):
                event_bus.publish(evt["active_order"])

    return ChatResponse(
        session_id=final_evt.get("session_id", ""),
        reply=final_evt.get("reply", ""),
        tool_calls=final_evt.get("tool_calls", []),
        cart=final_evt.get("cart", {}),
        pending_confirmation=final_evt.get("pending_confirmation"),
        active_order=final_evt.get("active_order"),
        usage=final_evt.get("usage", {}),
        mode=final_evt.get("mode", "groq"),
        model=final_evt.get("model", ""),
    )


@router.get("/sessions/{session_id}")
def get_chat_session(
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = db.get(ChatSession, session_id)
    if not session or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="Chat session not found")
    msgs = db.scalars(
        select(ChatMessage).where(ChatMessage.session_id == session.id).order_by(ChatMessage.created_at.asc())
    ).all()
    return {
        "session_id": session.id,
        "pending_confirmation_id": session.pending_confirmation_id,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "tool_calls": m.tool_calls,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in msgs
        ],
    }
