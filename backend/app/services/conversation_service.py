from __future__ import annotations

import json

from ..models.database import Database, utc_now
from .errors import NotFoundError


def to_message(row) -> dict:
    return {**dict(row), "sources": json.loads(row["sources"])}


class ConversationService:
    def __init__(self, database: Database) -> None:
        self.database = database

    def list(self) -> list[dict]:
        with self.database.connect() as db:
            rows = db.execute(
                "SELECT * FROM conversations ORDER BY updated_at DESC, id DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def get(self, conversation_id: int) -> dict:
        with self.database.connect() as db:
            row = db.execute(
                "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone()
        if row is None:
            raise NotFoundError("Разговор не найден.")
        return dict(row)

    def messages(self, conversation_id: int, limit: int = 500) -> list[dict]:
        self.get(conversation_id)
        with self.database.connect() as db:
            rows = db.execute(
                "SELECT * FROM messages WHERE conversation_id = ? "
                "ORDER BY id DESC LIMIT ?",
                (conversation_id, limit),
            ).fetchall()
        return [to_message(row) for row in reversed(rows)]

    def save_turn(
        self,
        conversation_id: int | None,
        user_text: str | None,
        reply: str,
        sources: list[dict],
        open_topic: str,
        topic: str = "",
    ) -> tuple[int, dict]:
        """Store both sides of a turn in one transaction."""
        now = utc_now()
        with self.database.connect() as db:
            if conversation_id is None:
                title = " ".join((user_text or reply).split())[:48]
                conversation_id = db.execute(
                    "INSERT INTO conversations (title, created_at, updated_at) "
                    "VALUES (?, ?, ?)",
                    (title, now, now),
                ).lastrowid
            insert = (
                "INSERT INTO messages "
                "(conversation_id, role, content, sources, created_at) "
                "VALUES (?, ?, ?, ?, ?)"
            )
            if user_text is not None:
                db.execute(insert, (conversation_id, "user", user_text, "[]", now))
            message_id = db.execute(
                insert,
                (conversation_id, "assistant", reply,
                 json.dumps(sources, ensure_ascii=False), now),
            ).lastrowid
            db.execute(
                "UPDATE conversations SET updated_at = ?, open_topic = ? WHERE id = ?",
                (now, open_topic, conversation_id),
            )
            db.execute("UPDATE messages SET topic = ? WHERE id = ?",
                       (topic, message_id))
            row = db.execute(
                "SELECT * FROM messages WHERE id = ?", (message_id,)
            ).fetchone()
        return conversation_id, to_message(row)

    def messages_today(self) -> int:
        with self.database.connect() as db:
            return db.execute(
                "SELECT COUNT(*) FROM messages WHERE role = 'user' "
                "AND substr(created_at, 1, 10) = ?",
                (utc_now()[:10],),
            ).fetchone()[0]

    def open_topics(self, exclude: int | None, limit: int = 3) -> list[str]:
        return [
            item["open_topic"]
            for item in self.list()
            if item["open_topic"] and item["id"] != exclude
        ][:limit]

    def delete(self, conversation_id: int) -> None:
        self.get(conversation_id)
        with self.database.connect() as db:
            db.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
