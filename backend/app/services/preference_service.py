from ..models.database import Database
from .errors import ServiceError

DEFAULTS = {"city": "", "reply_length": "short", "sharpness": "normal", "initiative": "on"}
ALLOWED = {
    "reply_length": ("short", "detailed"),
    "sharpness": ("soft", "normal", "sharp"),
    "initiative": ("on", "off"),
}


class PreferenceService:
    def __init__(self, database: Database) -> None:
        self.database = database

    def get(self) -> dict:
        with self.database.connect() as db:
            rows = db.execute("SELECT key, value FROM preferences").fetchall()
        return {**DEFAULTS, **{row["key"]: row["value"] for row in rows}}

    def update(self, changes: dict) -> dict:
        for key, value in changes.items():
            if key not in DEFAULTS or not isinstance(value, str):
                raise ServiceError(f"Неизвестная настройка: {key}")
            if key in ALLOWED and value not in ALLOWED[key]:
                raise ServiceError(f"Недопустимое значение настройки {key}.")
            if key == "city" and len(value) > 80:
                raise ServiceError("Слишком длинное название города.")
        with self.database.connect() as db:
            db.executemany(
                "INSERT INTO preferences (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                [(key, value.strip()) for key, value in changes.items()],
            )
        return self.get()

    def reset(self) -> dict:
        with self.database.connect() as db:
            db.execute("DELETE FROM preferences")
        return self.get()
