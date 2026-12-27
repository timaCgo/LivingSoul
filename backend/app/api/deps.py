from fastapi import Request

from ..services.chat_service import ChatService


def get_chat(request: Request) -> ChatService:
    return request.app.state.chat
