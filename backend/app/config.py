import os
from dataclasses import dataclass
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
ROOT_DIR = APP_DIR.parent.parent
DATA_DIR = APP_DIR / "data"


def load_env_file(path: Path) -> None:
    """Read KEY=VALUE lines; variables already set in the system win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


@dataclass(frozen=True)
class Settings:
    api_key: str
    base_url: str
    model: str
    timeout: float
    db_path: Path
    history_limit: int

    @property
    def ai_configured(self) -> bool:
        local = "localhost" in self.base_url or "127.0.0.1" in self.base_url
        return bool(self.base_url and self.model and (self.api_key or local))


def get_settings() -> Settings:
    load_env_file(ROOT_DIR / ".env")
    return Settings(
        api_key=os.getenv("AI_API_KEY", ""),
        base_url=os.getenv("AI_BASE_URL", "https://api.groq.com/openai/v1"),
        model=os.getenv("AI_MODEL", "openai/gpt-oss-120b"),
        timeout=float(os.getenv("AI_TIMEOUT", "60")),
        db_path=Path(os.getenv("DB_PATH") or DATA_DIR / "my_database.db"),
        history_limit=int(os.getenv("HISTORY_LIMIT", "24")),
    )
