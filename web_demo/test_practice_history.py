"""История вариантов без аудиомоделей, секретов и сетевых вызовов."""
from contextlib import closing
import sqlite3
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from account_data import AccountData, initialize_practice
from app import app

HISTORY = "/api/practice/history"
EMPTY = {"listening": {}, "speaking": {}}


class PracticeHistory(unittest.TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(app))

    def test_best_score_including_zero_private_to_the_session(self):
        response = self.client.get(HISTORY)
        self.assertIn("no-store", response.headers["cache-control"])
        key = response.json()["draft_key"]
        self.assertRegex(key, "^[a-f0-9]{64}$")
        self.assertNotIn(self.client.cookies["multilingo_demo"], response.text)
        self.assertEqual(response.json(), {**EMPTY, "draft_key": key})

        item = SimpleNamespace(block="1", answers=(1, 2, 3, 4, 5, 6))
        self.enterContext(patch("parts.listening._exercise", return_value=item))
        url = "/api/listening/1-101/check"
        self.assertEqual(self.client.post(url, json={"answers": [1] * 6}).status_code, 422)
        self.assertEqual(self.client.get(HISTORY).json()["listening"], {})
        for answers, best in [([2, 3, 4, 5, 6, 1], 0), ([1, 2, 3, 4, 5, 7], 5), ([1, 2, 3, 4, 6, 5], 5)]:
            answer = self.client.post(url + "?user_id=72", json={"answers": answers})
            self.assertEqual(answer.status_code, 200)
            self.assertEqual(self.client.get(HISTORY).json(), {
                "draft_key": key, "listening": {"1-101": {"score": best, "total": 6}}, "speaking": {},
            })

        with TestClient(app) as other:
            second = other.get(HISTORY + "?user_id=1").json()
            self.assertNotEqual(second.pop("draft_key"), key)
            self.assertEqual(second, EMPTY)
        self.client.cookies.clear()
        self.assertNotEqual(self.client.get(HISTORY).json()["draft_key"], key)

    def test_old_tab_cannot_submit_under_the_next_session(self):
        old = self.client.get(HISTORY).json()["draft_key"]
        self.client.cookies.clear()
        key = self.client.get(HISTORY).json()["draft_key"]
        self.assertNotEqual(old, key)
        item = SimpleNamespace(block="1", answers=(1, 2, 3, 4, 5, 6))
        self.enterContext(patch("parts.listening._exercise", return_value=item))
        url = "/api/listening/1-101/check"
        self.assertEqual(self.client.post(url, json={"draft_key": old, "answers": item.answers}).status_code, 409)
        with patch("app.voice.transcribe") as recognize:
            response = self.client.post("/api/speaking/transcribe", content=b"test",
                                        headers={"Content-Type": "audio/webm", "X-Practice-Draft": old},
                                        params=dict(variant_id=101, number=1, duration_seconds=10, ai_check=True))
            self.assertEqual(response.status_code, 409)
            recognize.assert_not_called()
        self.assertEqual(self.client.get(HISTORY).json(), {**EMPTY, "draft_key": key})
        self.assertEqual(self.client.post(url, json={"draft_key": key, "answers": item.answers}).status_code, 200)

    def test_recognition_counts_immediately_even_without_grade(self):
        self.enterContext(patch("app.speaking.interviews", return_value={101: {"questions": ["Where?", "When?"]}}))
        self.enterContext(patch("app.voice.transcribe", return_value="On Monday"))
        release = Event()

        def unavailable(*args):
            release.wait(5)
            return None

        self.enterContext(patch("parts.answer_feedback.evaluate", side_effect=unavailable))

        def send(**params):
            return self.client.post("/api/speaking/transcribe", params=params,
                                    headers={"Content-Type": "audio/webm"}, content=b"test")

        self.assertEqual(send().status_code, 200)  # Диктовка в словаре.
        params = dict(variant_id=101, duration_seconds=10, ai_check=True)
        self.assertEqual(send(number=3, **params).status_code, 404)
        with patch("app.voice.transcribe", side_effect=ValueError()):
            self.assertEqual(send(number=1, **params).status_code, 422)
        self.assertEqual(self.client.get(HISTORY).json()["speaking"], {})
        try:
            result = send(number=2, **params).json()
            self.assertEqual(self.client.get(HISTORY).json()["speaking"], {"101": [2]})
        finally:
            release.set()
        for ticket in (result["ticket"], send(number=2, **params).json()["ticket"],
                       send(number=1, **params).json()["ticket"]):
            feedback = self.client.post("/api/speaking/feedback", json={"ticket": ticket})
            self.assertIn("no score", feedback.json()["feedback"])
        self.assertEqual(self.client.get(HISTORY).json()["speaking"], {"101": [1, 2]})
        self.assertEqual(self.client.get("/api/me/progress").json()["attempts"], 0)

    def test_sqlite_keeps_only_bests_and_unique_question_numbers_by_account(self):
        db = self.enterContext(closing(sqlite3.connect(":memory:")))
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("CREATE TABLE users (id INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO users VALUES (1), (2)")
        initialize_practice(db)
        backend = SimpleNamespace(get_connection=lambda: db)
        data = AccountData(backend)
        for score in [0, 5, 4]:
            data.record_listening(1, "1-101", score, 6)
        data.record_listening(1, "3-9-101", 0, 7)
        for question in [4, 2, 4]:
            data.record_interview_question(1, 101, question)
        self.assertEqual(data.get_practice_history(2), EMPTY)
        data.record_interview_question(2, 101, 2)
        data.record_listening(2, "1-101", 6, 6)
        initialize_practice(db)
        self.assertEqual(AccountData(backend).get_practice_history(1), {
            "listening": {"1-101": {"score": 5, "total": 6}, "3-9-101": {"score": 0, "total": 7}},
            "speaking": {"101": [2, 4]},
        })
        db.execute("DELETE FROM users WHERE id=1")
        self.assertEqual(data.get_practice_history(1), EMPTY)
        self.assertEqual(data.get_practice_history(2), {
            "listening": {"1-101": {"score": 6, "total": 6}}, "speaking": {"101": [2]},
        })
