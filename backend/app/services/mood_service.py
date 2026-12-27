"""Temporary mood driven by what happens in the conversation."""

import re
from datetime import datetime, timezone

from ..models.database import Database, utc_now

MOODS = ("happy", "calm", "sad", "irritated", "curious", "tired", "excited")
DECAY_HOURS = 2
TIRED_AFTER = 40

# event -> (mood, intensity, reason shown in the interface)
EVENTS = {
    "pressure": ("irritated", 2, "давление или патриархальные взгляды"),
    "rude": ("irritated", 2, "грубость в разговоре"),
    "good_news": ("excited", 2, "хорошая новость"),
    "compliment": ("happy", 2, "приятные слова"),
    "bad_news": ("sad", 2, "собеседнику тяжело"),
    "question": ("curious", 1, "интересная тема"),
}

PATTERNS = (
    ("apology", r"\b(прости|извини|извиняюсь|сорри|виноват[а]?)\b"),
    ("rude", r"\b(дура|дурочка|тупая|идиотка|заткнись|бесишь|отстань|глупая|отвали|дебилка)\b"),
    ("pressure", r"((женщина|девушка|жена|ты) (должна|обязана)|не женское дело|место на кухне|делай что говорю)"),
    ("bad_news", r"(мне (очень )?(плохо|грустно|тяжело)|\bумер|расстал|уволили|провалил)"),
    ("good_news", r"(ура\b|получилось|я сдал|приняли на|меня повысили|я выиграл)"),
    ("compliment", r"(ты (такая )?(классная|милая|умная|лучшая|красивая)|люблю тебя|спасибо тебе)"),
    ("question", r"(почему|как ты думаешь|что ты думаешь|твоё мнение|твое мнение)"),
)


def detect_event(text: str) -> str:
    lowered = text.lower()
    for event, pattern in PATTERNS:
        if re.search(pattern, lowered):
            return event
    return "neutral"


def next_mood(current: dict, event: str, messages_today: int = 0) -> dict:
    name, intensity = current["name"], current["intensity"]
    if event == "apology" and name in ("irritated", "sad"):
        # Hurt feelings fade step by step, not after one "sorry".
        if intensity > 1:
            return {"name": name, "intensity": intensity - 1,
                    "reason": "извинения немного смягчили"}
        return {"name": "calm", "intensity": 1, "reason": "извинения приняты"}
    if event in EVENTS:
        new_name, strength, reason = EVENTS[event]
        if name == "irritated" and event in ("question", "compliment"):
            if intensity > 1:
                return {"name": name, "intensity": intensity - 1,
                        "reason": "раздражение постепенно проходит"}
        if new_name == name:
            strength = min(3, intensity + 1)
        return {"name": new_name, "intensity": strength, "reason": reason}
    if messages_today >= TIRED_AFTER and name in ("calm", "curious"):
        return {"name": "tired", "intensity": 1, "reason": "долгий день разговоров"}
    if intensity > 1:
        return {**current, "intensity": intensity - 1}
    if name not in ("calm", "tired"):
        return {"name": "calm", "intensity": 1, "reason": "разговор выровнялся"}
    return current


def decay(mood: dict, hours: float) -> dict:
    steps = int(hours // DECAY_HOURS)
    if steps <= 0:
        return mood
    if mood["intensity"] - steps >= 1:
        return {**mood, "intensity": mood["intensity"] - steps}
    return {"name": "calm", "intensity": 1, "reason": "прошло время"}


class MoodService:
    def __init__(self, database: Database) -> None:
        self.database = database

    def current(self) -> dict:
        with self.database.connect() as db:
            row = db.execute("SELECT * FROM mood WHERE id = 1").fetchone()
        if row is None:
            return {"name": "calm", "intensity": 1, "reason": "начало общения"}
        mood = {key: row[key] for key in ("name", "intensity", "reason")}
        elapsed = datetime.now(timezone.utc) - datetime.fromisoformat(row["updated_at"])
        return decay(mood, elapsed.total_seconds() / 3600)

    def history(self, limit: int = 15) -> list[dict]:
        with self.database.connect() as db:
            rows = db.execute(
                "SELECT * FROM mood_log ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(row) for row in rows]

    def save(self, mood: dict, source: str = "chat") -> None:
        previous = self.current()
        with self.database.connect() as db:
            if any(mood[k] != previous[k] for k in ("name", "reason")):
                db.execute(
                    "INSERT INTO mood_log (name, intensity, reason, source, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (mood["name"], mood["intensity"], mood["reason"], source, utc_now()),
                )
            db.execute(
                "INSERT INTO mood (id, name, intensity, reason, updated_at) "
                "VALUES (1, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET "
                "name = excluded.name, intensity = excluded.intensity, "
                "reason = excluded.reason, updated_at = excluded.updated_at",
                (mood["name"], mood["intensity"], mood["reason"], utc_now()),
            )

    def reset(self) -> None:
        with self.database.connect() as db:
            db.execute("DELETE FROM mood")
