import asyncio

from fastapi import APIRouter, Depends, Query

from ..services.chat_service import ChatService
from .deps import get_chat

router = APIRouter(prefix="/api", tags=["news"])


@router.get("/news")
async def news(
    query: str = Query(default="", max_length=80),
    chat: ChatService = Depends(get_chat),
):
    return await asyncio.to_thread(chat.news.headlines, query.strip(), 8)


@router.get("/news/aimi")
async def aimi_news(chat: ChatService = Depends(get_chat)):
    return await asyncio.to_thread(chat.news.character_news)


@router.get("/weather")
async def weather(
    city: str = Query(default="", max_length=80),
    chat: ChatService = Depends(get_chat),
):
    city = city.strip() or chat.preferences.get()["city"]
    return await asyncio.to_thread(chat.news.weather, city)
