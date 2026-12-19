"""Проверки учебного сервера без обращения к Cloud.ru."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from . import gateway
from .client import CloudError


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.key = "k" * 40
        self.token = "t" * 40
        self.headers = {"Authorization": "Bearer " + self.token}
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        model = patch.object(gateway, "generate", return_value="вокзал")
        self.generate = model.start()
        self.addCleanup(model.stop)
        self.state = Path(state.name)
        (self.state / "practice.enabled").touch()
        app = gateway.create_app(self.key, self.token, self.state)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_auth_required(self):
        for path, body in [("/v1/ask", {"prompt": "station"}), ("/v1/status", {})]:
            for headers in [{}, {"Authorization": "Bearer " + "x" * 40}]:
                with self.subTest(path=path, headers=headers):
                    response = self.client.post(path, headers=headers, json=body)
                    self.assertEqual(response.status_code, 401)
        self.generate.assert_not_called()

    def test_status_without_generation(self):
        response = self.client.post("/v1/status", headers=self.headers, json={})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"ready": True})
        self.generate.assert_not_called()

    def test_valid_question_at_limit(self):
        prompt = "a" * 2999 + "я"
        response = self.client.post("/v1/ask", headers=self.headers, json={"prompt": prompt})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"answer": "вокзал"})
        self.generate.assert_called_once_with(prompt, self.key)

    def test_invalid_fields(self):
        for body in [{}, {"prompt": ""}, {"prompt": "   "}, {"prompt": 7},
                     {"prompt": "a" * 3001}, {"prompt": "station", "model": "other"}]:
            with self.subTest(body=body):
                response = self.client.post("/v1/ask", headers=self.headers, json=body)
                self.assertEqual(response.status_code, 422)
        self.generate.assert_not_called()

    def test_body_limits(self):
        response = self.client.post("/v1/ask", headers=self.headers, content=b'{"prompt":"cat"}')
        self.assertEqual(response.status_code, 415)
        response = self.client.post("/v1/ask", headers=self.headers, json={"prompt": "x" * 16385})
        self.assertEqual(response.status_code, 413)
        self.generate.assert_not_called()

    def test_safe_error(self):
        self.generate.side_effect = CloudError(f"private-error {self.key} {self.token}")
        response = self.client.post("/v1/ask", headers=self.headers, json={"prompt": "station"})
        self.assertEqual(response.status_code, 502)
        for private in ["private-error", self.key, self.token]:
            self.assertNotIn(private, response.text)

    def test_rate_limit(self):
        for index in range(21):
            response = self.client.post("/v1/ask", headers=self.headers, json={"prompt": f"word {index}"})
            self.assertEqual(response.status_code, 200 if index < 20 else 429)
        self.assertEqual(self.generate.call_count, 20)

    def test_daily_counter_survives_restart(self):
        with tempfile.TemporaryDirectory() as state:
            with patch.object(gateway, "datetime") as clock:
                clock.now.return_value.date.return_value.isoformat.return_value = "2026-01-01"
                (Path(state) / "daily.json").write_text('{"date":"2026-01-01","count":999}')
                for expected in [200, 429]:
                    app = gateway.create_app(self.key, self.token, Path(state))
                    with TestClient(app) as client:
                        result = client.post("/v1/ask", headers=self.headers, json={"prompt": "hello"})
                        self.assertEqual(result.status_code, expected)
        self.generate.assert_called_once()

    def test_practice_status_without_token(self):
        response = self.client.post("/v1/practice/status", json={})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"ready": True})
        self.generate.assert_not_called()

    def test_practice_only_uses_educational_generation(self):
        body = {"prompt": "Translate station into Russian"}
        response = self.client.post("/v1/practice/ask", json=body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"answer": "вокзал"})
        self.assertEqual(self.client.post("/v1/ask", json=body).status_code, 401)
        self.generate.assert_called_once_with(body["prompt"], self.key, practice=True)

    def test_practice_disabled(self):
        (self.state / "practice.enabled").unlink()
        for action, body in [("status", {}), ("ask", {"prompt": "station"})]:
            with self.subTest(action=action):
                response = self.client.post(f"/v1/practice/{action}", json=body)
                self.assertEqual(response.status_code, 503)
        self.generate.assert_not_called()

    def test_practice_invalid_fields(self):
        for body in [{"prompt": ""}, {"prompt": "   "}, {"prompt": "station", "practice": False}]:
            with self.subTest(body=body):
                response = self.client.post("/v1/practice/ask", json=body)
                self.assertEqual(response.status_code, 422)
        self.generate.assert_not_called()

    def test_practice_and_legacy_share_1000_generations_per_utc_day(self):
        body = {"prompt": "station"}
        with patch.object(gateway, "datetime") as clock:
            date = clock.now.return_value.date.return_value.isoformat
            date.return_value = "2026-01-01"
            # Старый счётчик с отдельным полем practice тоже читается.
            (self.state / "daily.json").write_text('{"date":"2026-01-01","count":999,"practice":300}')
            for path, headers, expected in [
                ("/v1/practice/ask", {}, 200),
                ("/v1/practice/ask", {}, 429),
                ("/v1/ask", self.headers, 429),
                ("/v1/practice/status", {}, 200),
            ]:
                response = self.client.post(path, headers=headers, json=body)
                self.assertEqual(response.status_code, expected)
            self.generate.assert_called_once_with(body["prompt"], self.key, practice=True)
            date.return_value = "2026-01-02"
            response = self.client.post("/v1/practice/ask", json=body)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(self.generate.call_count, 2)

    def test_practice_safe_error(self):
        self.generate.side_effect = CloudError(f"private-error {self.key} {self.token}")
        response = self.client.post("/v1/practice/ask", json={"prompt": "station"})
        self.assertEqual(response.status_code, 502)
        for private in ["private-error", self.key, self.token]:
            self.assertNotIn(private, response.text)
