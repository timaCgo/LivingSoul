import json
from pathlib import Path


class CharacterService:
    def __init__(self, path: Path) -> None:
        data = json.loads(path.read_text(encoding="utf-8"))
        self.character: dict = data["character"]
        self.rules: dict = data["behavior_rules"]

    @property
    def name(self) -> str:
        return self.character["name"]

    def prompt_block(self) -> str:
        return (
            "БИОГРАФИЯ И ХАРАКТЕР (единственный источник фактов о тебе):\n"
            + json.dumps(self.character, ensure_ascii=False, separators=(",", ":"))
            + "\n\nПРАВИЛА ПОВЕДЕНИЯ:\n"
            + "\n".join(
                f"- {rule}" for group in self.rules.values() for rule in group
            )
        )
