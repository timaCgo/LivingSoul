from .config import DATA_DIR, Settings
from .models.database import Database
from .services.ai_service import AIService
from .services.character_service import CharacterService
from .services.chat_service import ChatService
from .services.news_service import NewsService
from .services.story_service import StoryService


def build_chat_service(settings: Settings) -> ChatService:
    return ChatService(
        database=Database(settings.db_path),
        ai=AIService(settings),
        character=CharacterService(DATA_DIR / "character.json"),
        stories=StoryService(DATA_DIR / "stories.json"),
        news=NewsService(),
        history_limit=settings.history_limit,
    )
