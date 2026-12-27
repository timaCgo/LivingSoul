"""Client for any OpenAI-compatible chat completions API."""

import json
import logging
import re
import urllib.error
import urllib.request

from ..config import Settings
from .errors import AINotConfiguredError, UpstreamError

logger = logging.getLogger(__name__)

HTTP_HINTS = {
    401: "Ключ API не принят. Проверь AI_API_KEY.",
    403: "Провайдер отклонил запрос. Проверь ключ и доступность сервиса.",
    404: "Модель или адрес не найдены. Проверь AI_MODEL и AI_BASE_URL.",
    429: "Превышен лимит запросов. Подожди немного и повтори.",
}


class AIService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def complete(self, messages: list[dict]) -> str:
        if not self.settings.ai_configured:
            raise AINotConfiguredError(
                "AI-модель не настроена: добавь AI_API_KEY в файл .env "
                "и перезапусти сервер."
            )
        payload = {
            "model": self.settings.model,
            "messages": messages,
            "temperature": 0.8,
            "max_tokens": 2000,
            "response_format": {"type": "json_object"},
        }
        try:
            body = self._post(payload)
        except urllib.error.HTTPError as error:
            if error.code != 400:
                raise self._http_failure(error) from error
            # Some providers do not support response_format.
            payload.pop("response_format")
            try:
                body = self._post(payload)
            except urllib.error.HTTPError as retry_error:
                raise self._http_failure(retry_error) from retry_error
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise UpstreamError("AI-сервис прислал неожиданный ответ.") from error
        if not content or not content.strip():
            raise UpstreamError("AI-сервис прислал пустой ответ. Повтори запрос.")
        return content

    def _post(self, payload: dict) -> dict:
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "LivingSoul/1.0",
        }
        if self.settings.api_key:
            headers["Authorization"] = f"Bearer {self.settings.api_key}"
        request = urllib.request.Request(
            self.settings.base_url.rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
        )
        try:
            with urllib.request.urlopen(
                request, timeout=self.settings.timeout
            ) as response:
                return json.load(response)
        except urllib.error.HTTPError:
            raise
        except (OSError, ValueError) as error:
            logger.warning("AI request failed: %s", error)
            raise UpstreamError(
                "Не удалось связаться с AI-сервисом. Проверь интернет "
                "и AI_BASE_URL."
            ) from error

    @staticmethod
    def _http_failure(error: urllib.error.HTTPError) -> UpstreamError:
        logger.warning("AI service returned HTTP %s", error.code)
        return UpstreamError(
            HTTP_HINTS.get(error.code, f"AI-сервис вернул ошибку {error.code}.")
        )


def parse_model_reply(raw: str, field: str = "reply") -> dict:
    """Extract the structured answer, accepting plain text as a reply."""
    text = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            data = json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict):
            reply = data.get(field)
            if isinstance(reply, str) and reply.strip():
                return {**data, field: reply.strip()}
    if field != "reply" or not text or text.startswith(("{", "```")):
        raise UpstreamError("Ответ модели повреждён. Повтори запрос.")
    return {field: text}
