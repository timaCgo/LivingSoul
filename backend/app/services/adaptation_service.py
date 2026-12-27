"""Bounded parameters that move in response to the user's feedback.

Only topic weights, humour and initiative can change. The biography, the
behaviour rules and saved facts are never touched from here.
"""

from __future__ import annotations

from ..models.database import Database, utc_now
from .errors import NotFoundError, ServiceError

TOPICS = {
    "university": "учёба",
    "friends": "подруги",
    "tima": "Тима",
    "style": "мода и стиль",
    "daily": "повседневные дела",
    "psychology": "психология",
    "city": "город и новости",
}
WEIGHT_STEP, WEIGHT_MIN, WEIGHT_MAX = 0.2, 0.2, 2.0
LEVELS = {"humor": (1, 3, 2), "initiative": (0, 3, 2)}  # min, max, start
# After how many hours of silence Aimi writes first, by initiative level.
SILENCE_HOURS = {1: 24, 2: 8, 3: 2}

# rating -> (topic weight change, {level: change}, label)
RATINGS = {
    "like": (WEIGHT_STEP, {}, "понравилось"),
    "boring": (-WEIGHT_STEP, {}, "неинтересная тема"),
    "harsh": (0, {"humor": -1}, "слишком колко"),
    "livelier": (0, {"humor": 1}, "хочу веселее"),
    "pushy": (0, {"initiative": -1}, "слишком навязчиво"),
    "more": (0, {"initiative": 1}, "пиши первой чаще"),
}


class AdaptationService:
    def __init__(self, database: Database) -> None:
        self.database = database

    def parameters(self) -> dict:
        with self.database.connect() as db:
            stored = dict(db.execute("SELECT name, value FROM adaptation").fetchall())
        return {
            "topics": {t: stored.get(f"topic:{t}", 1.0) for t in TOPICS},
            **{name: int(stored.get(name, start))
               for name, (_, _, start) in LEVELS.items()},
        }

    def overview(self) -> dict:
        with self.database.connect() as db:
            log = db.execute(
                "SELECT * FROM adaptation_log ORDER BY id DESC LIMIT 20"
            ).fetchall()
        return {**self.parameters(), "topic_names": TOPICS,
                "log": [dict(row) for row in log]}

    def feedback(self, message_id: int, rating: str) -> dict:
        if rating not in RATINGS:
            raise ServiceError("Неизвестная оценка.")
        weight_change, level_changes, label = RATINGS[rating]
        with self.database.connect() as db:
            message = db.execute(
                "SELECT role, topic, rating FROM messages WHERE id = ?", (message_id,)
            ).fetchone()
            if message is None or message["role"] != "assistant":
                raise NotFoundError("Сообщение Aimi не найдено.")
            if message["rating"]:
                raise ServiceError("Это сообщение уже оценено.")
            if weight_change and message["topic"] not in TOPICS:
                raise ServiceError("У этой реплики нет определённой темы.")
        current = self.parameters()
        changes = []
        if weight_change:
            old = current["topics"][message["topic"]]
            new = round(min(WEIGHT_MAX, max(WEIGHT_MIN, old + weight_change)), 1)
            changes.append((f"topic:{message['topic']}",
                            TOPICS[message["topic"]], old, new))
        for name, delta in level_changes.items():
            low, high, _ = LEVELS[name]
            old = current[name]
            title = "юмор" if name == "humor" else "инициатива"
            changes.append((name, title, old, min(high, max(low, old + delta))))
        with self.database.connect() as db:
            db.execute("UPDATE messages SET rating = ? WHERE id = ?",
                       (rating, message_id))
            for name, title, old, new in changes:
                db.execute(
                    "INSERT INTO adaptation (name, value) VALUES (?, ?) "
                    "ON CONFLICT(name) DO UPDATE SET value = excluded.value",
                    (name, new),
                )
                db.execute(
                    "INSERT INTO adaptation_log "
                    "(title, old_value, new_value, reason, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (title, old, new, label, utc_now()),
                )
        return self.overview()

    def reset(self) -> dict:
        with self.database.connect() as db:
            db.execute("DELETE FROM adaptation")
            db.execute("DELETE FROM adaptation_log")
            db.execute("UPDATE messages SET rating = ''")
        return self.overview()
