import asyncio

from fastapi import APIRouter, Depends

from ..services.chat_service import ChatService
from .deps import get_chat

router = APIRouter(prefix="/api", tags=["life"])


@router.get("/profile")
def profile(chat: ChatService = Depends(get_chat)):
    character = chat.character.character
    return {
        "name": chat.character.name,
        "city": character["identity"]["current_location"],
        "summary": character["personality"]["summary"],
        "partner": character["relationships"]["relationship_history"].get("partner", ""),
        "friends": character["friendship"].get("friends", []),
        "interests": character["interests"],
    }


@router.get("/life")
def diary(chat: ChatService = Depends(get_chat)):
    return {"events": chat.life.list(), "mood_log": chat.mood.history()}


@router.post("/life/advance")
async def advance(chat: ChatService = Depends(get_chat)):
    return await asyncio.to_thread(chat.advance_life)


@router.delete("/life", status_code=204)
def reset_diary(chat: ChatService = Depends(get_chat)):
    chat.life.reset()


@router.get("/adaptation")
def adaptation(chat: ChatService = Depends(get_chat)):
    return chat.adaptation.overview()


@router.delete("/adaptation")
def reset_adaptation(chat: ChatService = Depends(get_chat)):
    return chat.adaptation.reset()
