from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Category = Literal["name", "interest", "preference", "event", "goal", "fact"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ChatRequest(Strict):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: int | None = Field(default=None, ge=1)
    news_url: str = Field(default="", max_length=2000)


class FeedbackRequest(Strict):
    rating: Literal["like", "boring", "harsh", "livelier", "pushy", "more"]


class InitiateRequest(Strict):
    conversation_id: int | None = Field(default=None, ge=1)


class MemoryIn(Strict):
    category: Category
    content: str = Field(min_length=1, max_length=300)


class PreferencesIn(Strict):
    city: str | None = Field(default=None, max_length=80)
    reply_length: Literal["short", "detailed"] | None = None
    sharpness: Literal["soft", "normal", "sharp"] | None = None
    initiative: Literal["on", "off"] | None = None
