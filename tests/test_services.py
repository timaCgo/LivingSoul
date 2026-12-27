import json
import tempfile
import threading
import unittest
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from backend.app.config import get_settings
from backend.app.container import build_chat_service
from backend.app.services.ai_service import parse_model_reply
from backend.app.services.errors import (
    AINotConfiguredError, NotFoundError, ServiceError, UpstreamError,
)
from backend.app.services.mood_service import decay, detect_event, next_mood
from backend.app.services.news_service import parse_rss


class FakeProvider(BaseHTTPRequestHandler):
    """Local stand-in for the model API. Used by tests only."""

    requests: list = []
    queue: list = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.requests.append(body)
        status, content = self.queue.pop(0)
        self.send_response(status)
        self.end_headers()
        if status == 200:
            payload = {"choices": [{"message": {"content": content}}]}
            self.wfile.write(json.dumps(payload).encode())

    def log_message(self, *args):
        pass


def model_answer(reply="Ну допустим.", **extra):
    return 200, json.dumps({"reply": reply, **extra}, ensure_ascii=False)


class ChatTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeProvider)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        FakeProvider.requests.clear()
        FakeProvider.queue.clear()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.settings = replace(
            get_settings(),
            api_key="test",
            base_url=f"http://127.0.0.1:{self.server.server_port}/v1",
            db_path=Path(folder.name) / "test.db",
        )
        self.chat = build_chat_service(self.settings)

    def system_prompt(self):
        return FakeProvider.requests[-1]["messages"][0]["content"]

    def test_character_and_all_stories_are_loaded(self):
        self.assertEqual(self.chat.character.name, "Aimi")
        self.assertEqual(len(self.chat.stories.stories), 31)
        self.assertTrue(all(s["type"] == "fictional" for s in self.chat.stories.stories))

    def test_every_story_can_be_selected(self):
        for story in self.chat.stories.stories:
            found = self.chat.stories.relevant(
                f"{story['title']} {story['description']}", limit=3
            )
            self.assertIn(story, found, story["title"])

    def test_turn_is_saved_and_history_is_sent_back(self):
        FakeProvider.queue += [model_answer("Первый"), model_answer("Второй")]
        first = self.chat.send("Привет")
        self.chat.send("Ещё раз", first["conversation_id"])
        sent = [m["content"] for m in FakeProvider.requests[-1]["messages"][1:]]
        self.assertEqual(sent, ["Привет", "Первый", "Ещё раз"])
        messages = self.chat.conversations.messages(first["conversation_id"])
        self.assertEqual(len(messages), 4)

    def test_history_survives_restart(self):
        FakeProvider.queue.append(model_answer())
        result = self.chat.send("Запомни разговор")
        reopened = build_chat_service(self.settings)
        self.assertEqual(
            len(reopened.conversations.messages(result["conversation_id"])), 2
        )

    def test_memory_is_saved_used_edited_and_forgotten(self):
        fact = {"category": "name", "content": "Зовут Арман"}
        FakeProvider.queue += [model_answer(memories=[fact]), model_answer()]
        saved = self.chat.send("Меня зовут Арман")["saved_memories"]
        self.chat.send("Как меня зовут?")
        self.assertIn("Зовут Арман", self.system_prompt())
        self.chat.memory.update(saved[0]["id"], "name", "Зовут Алан")
        self.assertEqual(self.chat.memory.list()[0]["content"], "Зовут Алан")
        FakeProvider.queue.append(model_answer(forget=[saved[0]["id"]]))
        self.chat.send("Забудь моё имя")
        self.assertEqual(self.chat.memory.list(), [])

    def test_invalid_and_secret_facts_are_not_saved(self):
        FakeProvider.queue.append(model_answer(memories=[
            {"category": "fact", "content": "Мой пароль qwerty"},
            {"category": "fact", "content": "Карта 4111 1111 1111 1111"},
            {"category": "unknown", "content": "x"},
            "строка",
        ]))
        self.chat.send("Вот данные")
        self.assertEqual(self.chat.memory.list(), [])

    def test_duplicates_and_single_name(self):
        self.chat.memory.add("interest", "Любит горы")
        self.chat.memory.add("interest", "любит  горы!")
        self.chat.memory.add("name", "Анна")
        self.chat.memory.add("name", "Аня")
        self.assertEqual(len(self.chat.memory.list()), 2)
        with self.assertRaises(NotFoundError):
            self.chat.memory.delete(999)

    def test_failed_turn_saves_nothing(self):
        FakeProvider.queue.append((429, ""))
        with self.assertRaisesRegex(UpstreamError, "лимит"):
            self.chat.send("Ты дура")
        self.assertEqual(self.chat.conversations.list(), [])
        self.assertEqual(self.chat.mood.current()["name"], "calm")

    def test_retry_without_response_format(self):
        FakeProvider.queue += [(400, ""), model_answer("Ок")]
        self.assertEqual(self.chat.send("Привет")["message"]["content"], "Ок")
        self.assertNotIn("response_format", FakeProvider.requests[-1])

    def test_missing_key_is_reported(self):
        chat = build_chat_service(
            replace(self.settings, api_key="", base_url="https://example.invalid/v1")
        )
        with self.assertRaises(AINotConfiguredError):
            chat.send("Привет")

    def test_mood_changes_and_reaches_prompt(self):
        FakeProvider.queue.append(model_answer())
        result = self.chat.send("Ты тупая")
        self.assertEqual(result["mood"]["name"], "irritated")
        self.assertIn("задета грубостью", self.system_prompt())
        with self.assertRaises(ServiceError):
            self.chat.initiate(result["conversation_id"])

    def test_rude_only_after_rudeness(self):
        FakeProvider.queue += [model_answer(), model_answer()]
        self.chat.send("Расскажи что-нибудь")
        self.assertIn("Не груби", self.system_prompt())
        self.chat.send("Ты дура")
        self.assertIn("Тебя задели", self.system_prompt())

    def test_open_topic_and_initiative(self):
        FakeProvider.queue += [
            model_answer(open_topic="подготовка к экзамену"),
            model_answer("Ну что там с экзаменом?"),
        ]
        first = self.chat.send("Скоро экзамен")
        self.chat.initiate(first["conversation_id"])
        self.assertIn("подготовка к экзамену", self.system_prompt())
        messages = self.chat.conversations.messages(first["conversation_id"])
        self.assertEqual([m["role"] for m in messages], ["user", "assistant", "assistant"])

    def test_preferences(self):
        self.chat.preferences.update({"city": "Sakarya", "sharpness": "soft"})
        self.assertEqual(self.chat.preferences.get()["sharpness"], "soft")
        with self.assertRaises(ServiceError):
            self.chat.preferences.update({"sharpness": "max"})
        self.assertEqual(self.chat.preferences.reset()["city"], "")

    def test_news_reaches_prompt_with_source(self):
        item = {"title": "Заголовок", "url": "https://example.com/a",
                "source": "Издание", "date": "2026-12-27T01:00:00+00:00"}
        self.chat.news.headlines = lambda query="", limit=5: [item]
        FakeProvider.queue.append(model_answer())
        result = self.chat.send("Какие новости?")
        self.assertIn("Заголовок (Издание", self.system_prompt())
        self.assertEqual(result["message"]["sources"], [item])

    def test_news_failure_is_told_to_model(self):
        def fail(query="", limit=5):
            raise UpstreamError("Источник сейчас недоступен.")

        self.chat.news.headlines = fail
        FakeProvider.queue.append(model_answer())
        result = self.chat.send("Какие новости?")
        self.assertIn("Новости получить не удалось", self.system_prompt())
        self.assertEqual(result["message"]["sources"], [])


def episode(**changes):
    data = {"title": "Пара", "text": "Сходила на пару с Арай.", "people": ["Арай"],
            "continues": None, "mood": "happy", "reason": "удачный день"}
    return 200, json.dumps({**data, **changes}, ensure_ascii=False)


class LifeAndAdaptationTests(ChatTestCase):
    def test_diary_continues_and_changes_mood(self):
        FakeProvider.queue.append(episode())
        first = self.chat.advance_life()
        self.assertEqual(first["mood"]["name"], "happy")
        self.assertEqual(self.chat.mood.history()[0]["source"], "diary")
        FakeProvider.queue += [episode(continues=first["event"]["id"]), model_answer()]
        second = self.chat.advance_life()
        self.assertIn("Сходила на пару", self.system_prompt())
        self.assertEqual(second["event"]["continues"], first["event"]["id"])
        self.assertNotEqual(second["event"]["topic"], first["event"]["topic"])
        self.chat.send("Как дела?")
        self.assertIn("ТВОЙ ДНЕВНИК", self.system_prompt())

    def test_invented_people_are_rejected(self):
        FakeProvider.queue.append(episode(people=["Незнакомец"]))
        with self.assertRaises(UpstreamError):
            self.chat.advance_life()
        self.assertEqual(self.chat.life.list(), [])

    def test_feedback_changes_bounded_parameters_and_reset(self):
        FakeProvider.queue += [model_answer(topic="friends") for _ in range(8)]
        for number in range(7):
            message = self.chat.send("Привет")["message"]
            self.chat.adaptation.feedback(message["id"], "boring")
        self.assertEqual(self.chat.adaptation.parameters()["topics"]["friends"], 0.2)
        with self.assertRaises(ServiceError):
            self.chat.adaptation.feedback(message["id"], "like")
        self.chat.send("Ещё")
        self.assertIn("Сама не поднимай темы: подруги", self.system_prompt())
        self.assertEqual(self.chat.adaptation.reset()["topics"]["friends"], 1.0)

    def test_writes_first_only_after_silence(self):
        FakeProvider.queue.append(model_answer())
        conversation = self.chat.send("Привет")["conversation_id"]
        self.assertIsNone(self.chat.come_back(conversation)["message"])
        with self.chat.conversations.database.connect() as db:
            db.execute("UPDATE messages SET created_at = '2020-01-01T00:00:00+00:00'")
        FakeProvider.queue += [episode(), model_answer("Я вернулась")]
        self.assertEqual(
            self.chat.come_back(conversation)["message"]["content"], "Я вернулась")
        self.assertIsNone(self.chat.come_back(conversation)["message"])

    def test_only_feed_news_can_be_discussed(self):
        item = {"title": "Заголовок", "url": "https://example.com/n",
                "source": "Издание", "date": ""}
        self.chat.news.headlines = lambda query="", limit=5: [item]
        with self.assertRaises(ServiceError):
            self.chat.send("Обсудим", news_url=item["url"])
        self.chat.news.character_news()
        FakeProvider.queue.append(model_answer())
        result = self.chat.send("Обсудим", news_url=item["url"])
        self.assertEqual(result["message"]["sources"], [item])

    def test_old_database_is_upgraded(self):
        with self.chat.conversations.database.connect() as db:
            db.execute("ALTER TABLE messages DROP COLUMN topic")
            db.execute("ALTER TABLE messages DROP COLUMN rating")
        FakeProvider.queue.append(model_answer())
        build_chat_service(self.settings).send("Привет")


# The inherited chat tests already run in ChatTestCase.
for _name in [n for n in vars(ChatTestCase) if n.startswith("test_")]:
    setattr(LifeAndAdaptationTests, _name, None)


class PureFunctionTests(unittest.TestCase):
    def test_reply_parsing(self):
        self.assertEqual(parse_model_reply('```json\n{"reply":"да"}\n```')["reply"], "да")
        self.assertEqual(parse_model_reply("просто текст")["reply"], "просто текст")
        with self.assertRaises(UpstreamError):
            parse_model_reply('{"reply": "обрыв')

    def test_mood_rules(self):
        angry = {"name": "irritated", "intensity": 3, "reason": ""}
        self.assertEqual(next_mood(angry, "apology")["intensity"], 2)
        self.assertEqual(next_mood(angry, "neutral")["intensity"], 2)
        self.assertEqual(decay(angry, 10)["name"], "calm")
        self.assertEqual(detect_event("Ура, получилось!"), "good_news")
        self.assertEqual(detect_event("обычное сообщение"), "neutral")

    def test_rss_parsing_skips_unsafe_links(self):
        xml = (
            b"<rss><channel><item><title>A</title><link>javascript:x</link></item>"
            b"<item><title>B</title><link>https://e.com</link><source>S</source>"
            b"<pubDate>Sun, 27 Dec 2026 01:00:00 GMT</pubDate></item></channel></rss>"
        )
        items = parse_rss(xml, 5)
        self.assertEqual([i["title"] for i in items], ["B"])
        self.assertTrue(items[0]["date"].startswith("2026-12-27"))
        with self.assertRaises(UpstreamError):
            parse_rss(b"<html>", 5)


if __name__ == "__main__":
    unittest.main()
