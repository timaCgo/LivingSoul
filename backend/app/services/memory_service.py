from __future__ import annotations

import re

from ..models.database import Database, utc_now
from .errors import NotFoundError, ServiceError

CATEGORIES = ("name", "interest", "preference", "event", "goal", "fact")
MAX_LENGTH = 300
SECRET_PATTERNS = (
    r"\d(?:[ -]?\d){11,18}",  # card and document numbers
    r"(?i)(парол|password|api[_ -]?key|cvv|пин-?код)",
    r"\b(sk|gsk)[-_][A-Za-z0-9_-]{16,}",
)


def normalize(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower().replace("ё", "е")))


class MemoryService:
    def __init__(self, database: Database) -> None:
        self.database = database

    def list(self) -> list[dict]:
        with self.database.connect() as db:
            rows = db.execute(
                "SELECT * FROM memories ORDER BY category = 'name' DESC, "
                "updated_at DESC, id DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def add(self, category: str, content: str, origin: str = "manual") -> dict:
        category, content = self._validate(category, content)
        now = utc_now()
        with self.database.connect() as db:
            rows = db.execute(
                "SELECT * FROM memories WHERE category = ?", (category,)
            ).fetchall()
            # There is only one name; other categories skip exact repeats.
            same = next(
                (
                    row for row in rows
                    if category == "name" or normalize(row["content"]) == normalize(content)
                ),
                None,
            )
            if same:
                memory_id = same["id"]
                db.execute(
                    "UPDATE memories SET content = ?, origin = ?, updated_at = ? "
                    "WHERE id = ?",
                    (content, origin, now, memory_id),
                )
            else:
                memory_id = db.execute(
                    "INSERT INTO memories "
                    "(category, content, origin, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (category, content, origin, now, now),
                ).lastrowid
        return self.get(memory_id)

    def get(self, memory_id: int) -> dict:
        with self.database.connect() as db:
            row = db.execute(
                "SELECT * FROM memories WHERE id = ?", (memory_id,)
            ).fetchone()
        if row is None:
            raise NotFoundError("Такого воспоминания нет.")
        return dict(row)

    def update(self, memory_id: int, category: str, content: str) -> dict:
        self.get(memory_id)
        category, content = self._validate(category, content)
        with self.database.connect() as db:
            db.execute(
                "UPDATE memories SET category = ?, content = ?, "
                "origin = 'manual', updated_at = ? WHERE id = ?",
                (category, content, utc_now(), memory_id),
            )
        return self.get(memory_id)

    def delete(self, memory_id: int) -> None:
        self.get(memory_id)
        with self.database.connect() as db:
            db.execute("DELETE FROM memories WHERE id = ?", (memory_id,))

    def apply_model_changes(self, facts: object, forget: object) -> list[dict]:
        """Save facts proposed by the model; invalid entries are ignored."""
        if isinstance(forget, list):
            for memory_id in forget:
                if type(memory_id) is int:
                    try:
                        self.delete(memory_id)
                    except NotFoundError:
                        continue
        saved = []
        if isinstance(facts, list):
            for fact in facts[:4]:
                if not isinstance(fact, dict):
                    continue
                try:
                    saved.append(
                        self.add(fact.get("category"), fact.get("content"), "chat")
                    )
                except ServiceError:
                    continue
        return saved

    @staticmethod
    def _validate(category: object, content: object) -> tuple[str, str]:
        if category not in CATEGORIES:
            raise ServiceError("Неизвестная категория памяти.")
        if not isinstance(content, str) or not content.strip():
            raise ServiceError("Пустое воспоминание сохранить нельзя.")
        content = content.strip()
        if len(content) > MAX_LENGTH:
            raise ServiceError(f"Не длиннее {MAX_LENGTH} символов.")
        if any(re.search(pattern, content) for pattern in SECRET_PATTERNS):
            raise ServiceError("Пароли, ключи и номера документов не сохраняются.")
        return category, content
