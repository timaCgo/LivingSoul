import asyncio

from fastapi import APIRouter, Depends, Request

from ..models.schemas import ChatRequest, FeedbackRequest, InitiateRequest
from ..services.chat_service import ChatService
from .deps import get_chat

router = APIRouter(prefix="/api", tags=["chat"])


@router.get("/status")
def status(request: Request, chat: ChatService = Depends(get_chat)):
    return {"name": chat.character.name,
            "ai_configured": request.app.state.settings.ai_configured,
            "model": request.app.state.settings.model,
            "stories": len(chat.stories.stories)}


@router.post("/chat")
async def send(body: ChatRequest, chat: ChatService = Depends(get_chat)):
    return await asyncio.to_thread(
        chat.send, body.message, body.conversation_id, body.news_url
    )


@router.post("/chat/initiate")
async def initiate(body: InitiateRequest, chat: ChatService = Depends(get_chat)):
    return await asyncio.to_thread(chat.initiate, body.conversation_id)


@router.post("/chat/return")
async def come_back(body: InitiateRequest, chat: ChatService = Depends(get_chat)):
    return await asyncio.to_thread(chat.come_back, body.conversation_id)


@router.post("/messages/{message_id}/feedback")
def feedback(
    message_id: int, body: FeedbackRequest, chat: ChatService = Depends(get_chat)
):
    return chat.adaptation.feedback(message_id, body.rating)


@router.get("/conversations")
def conversations(chat: ChatService = Depends(get_chat)):
    return chat.conversations.list()


@router.get("/conversations/{conversation_id}/messages")
def messages(conversation_id: int, chat: ChatService = Depends(get_chat)):
    return chat.conversations.messages(conversation_id)


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete(conversation_id: int, chat: ChatService = Depends(get_chat)):
    chat.conversations.delete(conversation_id)
