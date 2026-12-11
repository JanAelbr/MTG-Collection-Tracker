from fastapi import APIRouter, HTTPException, Request

from api.schemas import ChatMessageRequest, ChatReply, ChatStatus
from api.services.chat_service import (
    ChatNotConfigured,
    ChatProviderError,
    answer_chat,
    profile_id_from_headers,
)
from lib.config import load_chat_config

router = APIRouter(prefix="/chat", tags=["chat"])


@router.get("", response_model=ChatStatus)
def chat_status() -> dict:
    return load_chat_config().status()


@router.post("/messages", response_model=ChatReply)
async def chat_messages(body: ChatMessageRequest, request: Request) -> dict:
    messages = [message.model_dump() for message in body.messages]
    try:
        reply = await answer_chat(
            messages,
            profile_id=profile_id_from_headers(request.headers),
        )
    except ChatNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ChatProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"reply": reply}
