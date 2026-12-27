from fastapi import APIRouter, Depends

from ..services.chat_service import ChatService
from .deps import get_chat

router = APIRouter(prefix="/api/mood", tags=["mood"])


@router.get("")
def current(chat: ChatService = Depends(get_chat)):
    return chat.mood.current()


@router.delete("")
def reset(chat: ChatService = Depends(get_chat)):
    chat.mood.reset()
    return chat.mood.current()
