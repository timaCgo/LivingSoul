from fastapi import APIRouter, Depends

from ..models.schemas import PreferencesIn
from ..services.chat_service import ChatService
from .deps import get_chat

router = APIRouter(prefix="/api/preferences", tags=["preferences"])


@router.get("")
def current(chat: ChatService = Depends(get_chat)):
    return chat.preferences.get()


@router.patch("")
def update(body: PreferencesIn, chat: ChatService = Depends(get_chat)):
    return chat.preferences.update(body.model_dump(exclude_none=True))


@router.delete("")
def reset(chat: ChatService = Depends(get_chat)):
    return chat.preferences.reset()
