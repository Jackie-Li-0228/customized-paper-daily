from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.agents.runtime import chat_with_project_agent
from app.db.base import get_db
from app.models.schemas import AgentChatRequest, AgentChatResponse

router = APIRouter(prefix="/agent", tags=["agent"])


@router.post("/chat", response_model=AgentChatResponse)
async def agent_chat_endpoint(payload: AgentChatRequest, db: Session = Depends(get_db)):
    try:
        return await chat_with_project_agent(db, payload.project_id, payload.message, payload.history)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
