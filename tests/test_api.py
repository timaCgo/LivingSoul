import importlib.util
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

MISSING = [n for n in ("fastapi", "httpx") if importlib.util.find_spec(n) is None]


@unittest.skipIf(MISSING, f"не установлено: {', '.join(MISSING)}")
class ApiTests(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient

        from backend.app.config import get_settings
        from backend.app.main import create_app

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = replace(
            get_settings(), api_key="", base_url="https://example.invalid/v1",
            db_path=Path(folder.name) / "api.db",
        )
        self.client = TestClient(create_app(settings))

    def test_pages_and_status(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/api/status").json()["stories"], 31)

    def test_memory_crud(self):
        body = {"category": "goal", "content": "Выучить турецкий"}
        created = self.client.post("/api/memory", json=body)
        self.assertEqual(created.status_code, 201)
        url = f"/api/memory/{created.json()['id']}"
        self.assertEqual(self.client.put(url, json=body).status_code, 200)
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.delete(url).status_code, 404)

    def test_validation_and_errors(self):
        self.assertEqual(
            self.client.post("/api/chat", json={"message": "  "}).status_code, 422
        )
        self.assertEqual(
            self.client.post("/api/chat", json={"message": "Привет"}).status_code, 503
        )
        self.assertEqual(
            self.client.get("/api/conversations/5/messages").status_code, 404
        )

    def test_preferences_and_mood(self):
        response = self.client.patch("/api/preferences", json={"city": "Sakarya"})
        self.assertEqual(response.json()["city"], "Sakarya")
        self.assertEqual(self.client.get("/api/mood").json()["name"], "calm")


if __name__ == "__main__":
    unittest.main()
