from fastapi import APIRouter, Depends

from ..models.schemas import MemoryIn
from ..services.chat_service import ChatService
from .deps import get_chat

router = APIRouter(prefix="/api/memory", tags=["memory"])


@router.get("")
def list_memories(chat: ChatService = Depends(get_chat)):
    return chat.memory.list()


@router.post("", status_code=201)
def add(body: MemoryIn, chat: ChatService = Depends(get_chat)):
    return chat.memory.add(body.category, body.content)


@router.put("/{memory_id}")
def update(memory_id: int, body: MemoryIn, chat: ChatService = Depends(get_chat)):
    return chat.memory.update(memory_id, body.category, body.content)


@router.delete("/{memory_id}", status_code=204)
def delete(memory_id: int, chat: ChatService = Depends(get_chat)):
    chat.memory.delete(memory_id)
