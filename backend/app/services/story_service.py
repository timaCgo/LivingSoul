import json
import re
from pathlib import Path

CATEGORY_HINTS = {
    "university": "универ учеба учёба экзамен лекция пара сессия презентация",
    "friendship": "друг подруга друзья встреча опоздал жалуется обиделась",
    "relationships": "отношения парень девушка конфликт ревность должна прости",
    "personal_growth": "цель мечта ошибка попробовать боюсь получилось спор",
    "daily_life": "вечер прогулка скучно день музыка макияж отдых",
    "interests": "духи парфюм одежда стиль психология купить мода",
}


def stems(text: str) -> set[str]:
    """Cheap stemming for Russian: compare the first five letters."""
    words = re.findall(r"[a-zа-яё]{4,}", text.lower())
    return {word.replace("ё", "е")[:5] for word in words}


class StoryService:
    def __init__(self, path: Path) -> None:
        self.stories: list[dict] = json.loads(
            path.read_text(encoding="utf-8")
        )["stories"]

    def relevant(self, text: str, limit: int = 3) -> list[dict]:
        query = stems(text)
        if not query:
            return []
        scored = []
        for story in self.stories:
            body = f"{story['title']} {story['description']} {' '.join(story['traits'])}"
            score = 2 * len(query & stems(body))
            score += len(query & stems(CATEGORY_HINTS.get(story["category"], "")))
            if score:
                scored.append((score, -story["id"], story))
        scored.sort(key=lambda item: item[:2], reverse=True)
        return [story for *_, story in scored[:limit]]
