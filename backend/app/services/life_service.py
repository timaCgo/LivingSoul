"""Aimi's fictional diary: new episodes that continue the earlier ones."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from ..models.database import Database, utc_now
from .adaptation_service import TOPICS
from .errors import UpstreamError
from .mood_service import MOODS

EPISODE_HOURS = 6
# City news is a topic for chat, not for invented episodes.
DIARY_TOPICS = tuple(topic for topic in TOPICS if topic != "city")

PROMPT = """Ты пишешь следующий эпизод вымышленного дневника персонажа {name}.
Это художественный текст, а не факты о реальном мире.

БИОГРАФИЯ:
{biography}

УЖЕ ПРОИЗОШЛО (от старых к новым):
{events}

Тема нового эпизода: {topic}. Сегодня {today}.

Правила:
- 2–4 предложения от первого лица, обычное повседневное событие;
- не противоречь прошлым эпизодам; если что-то изменилось, объясни почему;
- по возможности продолжи незаконченную линию и укажи номер прошлого эпизода;
- из людей только Тима и подруги: {friends}; других имён не придумывай;
- не упоминай реальные новости, катастрофы, болезни и насилие.

Ответь одним JSON-объектом:
{{"title": "короткий заголовок", "text": "эпизод", "people": ["имена"],
"continues": номер эпизода или null, "mood": "{moods}", "reason": "почему такое настроение"}}"""


class LifeService:
    def __init__(self, database: Database) -> None:
        self.database = database

    def list(self, limit: int = 30) -> list[dict]:
        with self.database.connect() as db:
            rows = db.execute(
                "SELECT * FROM life_events ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [{**dict(row), "people": json.loads(row["people"])} for row in rows]

    def is_due(self) -> bool:
        events = self.list(1)
        if not events:
            return True
        age = datetime.now(timezone.utc) - datetime.fromisoformat(events[0]["created_at"])
        return age.total_seconds() >= EPISODE_HOURS * 3600

    def next_topic(self, weights: dict) -> str:
        """Highest weight wins; recently used topics are pushed back."""
        recent = [event["topic"] for event in self.list(6)]
        return max(
            DIARY_TOPICS,
            key=lambda topic: weights[topic] / (1 + recent.count(topic)),
        )

    def advance(self, ai, parse, character, weights: dict) -> dict:
        history = list(reversed(self.list(10)))
        friends = [f["name"] for f in character.character["friendship"].get("friends", [])]
        topic = self.next_topic(weights)
        prompt = PROMPT.format(
            name=character.name,
            biography=json.dumps(character.character, ensure_ascii=False,
                                 separators=(",", ":")),
            events="\n".join(f"№{e['id']}: {e['title']}. {e['text']}"
                             for e in history) or "пока ничего",
            topic=TOPICS[topic],
            today=datetime.now().strftime("%Y-%m-%d"),
            friends=", ".join(friends),
            moods="|".join(MOODS),
        )
        event = parse(
            ai.complete([{"role": "system", "content": prompt},
                         {"role": "user", "content": "Напиши эпизод."}]),
            field="text",
        )
        return self._save(event, topic, friends, {e["id"] for e in history})

    def _save(self, event: dict, topic: str, friends: list, known_ids: set) -> dict:
        title, text = event.get("title"), event.get("text")
        people = event.get("people") or []
        mood = event.get("mood")
        if not (isinstance(title, str) and title.strip() and isinstance(text, str)
                and mood in MOODS and isinstance(people, list)):
            raise UpstreamError("Эпизод получился неполным. Повтори.")
        if any(name not in [*friends, "Тима"] for name in people):
            raise UpstreamError("Модель придумала постороннего человека. Повтори.")
        continues = event.get("continues")
        if type(continues) is not int or continues not in known_ids:
            continues = None
        reason = str(event.get("reason") or title).strip()[:120]
        with self.database.connect() as db:
            event_id = db.execute(
                "INSERT INTO life_events (title, text, people, topic, mood, reason, "
                "continues, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (title.strip()[:100], text.strip()[:900],
                 json.dumps(people, ensure_ascii=False), topic, mood, reason,
                 continues, utc_now()),
            ).lastrowid
        return next(e for e in self.list(1) if e["id"] == event_id)

    def reset(self) -> None:
        with self.database.connect() as db:
            db.execute("DELETE FROM life_events")
