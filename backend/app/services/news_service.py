"""Weather from Open-Meteo and headlines from the Google News RSS feed."""

import json
import logging
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ElementTree
from email.utils import parsedate_to_datetime

from .errors import ServiceError, UpstreamError

logger = logging.getLogger(__name__)

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
NEWS_URL = "https://news.google.com/rss"
CACHE_SECONDS = 600
MAX_BYTES = 2_000_000

WEATHER_CODES = {
    0: "ясно", 1: "преимущественно ясно", 2: "переменная облачность",
    3: "пасмурно", 45: "туман", 48: "изморозь", 51: "слабая морось",
    53: "морось", 55: "сильная морось", 61: "небольшой дождь", 63: "дождь",
    65: "сильный дождь", 66: "ледяной дождь", 67: "сильный ледяной дождь",
    71: "небольшой снег", 73: "снег", 75: "сильный снег", 77: "снежная крупа",
    80: "кратковременный дождь", 81: "ливень", 82: "сильный ливень",
    85: "снегопад", 86: "сильный снегопад", 95: "гроза",
    96: "гроза с градом", 99: "сильная гроза с градом",
}


def parse_rss(xml: bytes, limit: int) -> list[dict]:
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError as error:
        raise UpstreamError("Лента новостей пришла повреждённой.") from error
    items = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not title or not link.startswith(("https://", "http://")):
            continue
        try:
            date = parsedate_to_datetime(item.findtext("pubDate") or "").isoformat()
        except (TypeError, ValueError):
            date = ""
        items.append({
            "title": title,
            "url": link,
            "source": (item.findtext("source") or "Google News").strip(),
            "date": date,
        })
    items.sort(key=lambda entry: entry["date"], reverse=True)
    return items[:limit]


class NewsService:
    def __init__(self, timeout: float = 10) -> None:
        self.timeout = timeout
        self._cache: dict[str, tuple[float, bytes]] = {}
        self._served: dict[str, dict] = {}

    def headlines(self, query: str = "", limit: int = 5) -> list[dict]:
        params = {"hl": "ru", "gl": "RU", "ceid": "RU:ru"}
        if query:
            url = f"{NEWS_URL}/search?" + urllib.parse.urlencode(
                {"q": f"{query} when:7d", **params}
            )
        else:
            url = f"{NEWS_URL}?" + urllib.parse.urlencode(params)
        return parse_rss(self._fetch(url), limit)

    def character_news(self, limit: int = 8) -> list[dict]:
        """Headlines about the character's city, topped up with country news."""
        items = self.headlines("Сакарья", limit)
        if len(items) < limit:
            known = {item["url"] for item in items}
            items += [item for item in self.headlines("Турция", limit)
                      if item["url"] not in known][:limit - len(items)]
        self._served.update({item["url"]: item for item in items})
        return items

    def served_item(self, url: str) -> dict:
        """Only links that came from the feed can be discussed."""
        if url not in self._served:
            raise ServiceError("Новость устарела. Обнови ленту и выбери снова.")
        return self._served[url]

    def weather(self, city: str) -> dict:
        if not city.strip():
            raise ServiceError("Город не указан. Добавь его в настройках.")
        places = self._json(GEOCODING_URL, {"name": city, "count": 1, "language": "ru"})
        if not places.get("results"):
            raise ServiceError(f"Город «{city}» не найден. Попробуй латиницей.")
        place = places["results"][0]
        data = self._json(FORECAST_URL, {
            "latitude": place["latitude"],
            "longitude": place["longitude"],
            "current": "temperature_2m,weather_code,wind_speed_10m",
            "timezone": "auto",
        })
        try:
            current = data["current"]
            return {
                "city": place["name"],
                "country": place.get("country", ""),
                "temperature": current["temperature_2m"],
                "wind": current["wind_speed_10m"],
                "description": WEATHER_CODES.get(current["weather_code"], "без описания"),
                "date": current["time"],
                "source": "Open-Meteo",
                "url": "https://open-meteo.com/",
            }
        except KeyError as error:
            raise UpstreamError("Сервис погоды прислал неполные данные.") from error

    def _json(self, url: str, params: dict) -> dict:
        try:
            return json.loads(self._fetch(f"{url}?{urllib.parse.urlencode(params)}"))
        except ValueError as error:
            raise UpstreamError("Сервис погоды прислал неверный ответ.") from error

    def _fetch(self, url: str) -> bytes:
        cached = self._cache.get(url)
        if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
            return cached[1]
        request = urllib.request.Request(url, headers={"User-Agent": "LivingSoul/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read(MAX_BYTES)
        except OSError as error:
            logger.warning("Request to %s failed: %s", url.split("?")[0], error)
            raise UpstreamError("Источник сейчас недоступен.") from error
        self._cache[url] = (time.monotonic(), body)
        return body
