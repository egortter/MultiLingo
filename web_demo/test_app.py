"""При установленном httpx запустить из web_demo командой python -m unittest -v."""
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.student = TestClient(app)
        self.addCleanup(self.student.close)

    def test_one_exercise_three_attempts(self):
        task = self.student.get("/api/lesson").json()
        self.assertEqual(len(task["choices"]), 3)
        self.assertNotIn("correct", task)
        for choice, expected in [("a", False), ("b", True), ("b", True)]:
            answer = {"exercise_id": task["exercise_id"], "answer": choice}
            response = self.student.post("/api/attempts", json=answer)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["correct"], expected)
            self.assertTrue(response.json()["feedback"])
        summary = {"attempts": 3, "correct": 2, "solved": 1}
        self.assertEqual(response.json()["progress"], summary)
        self.assertEqual(self.student.get("/api/me/progress").json(), summary)
        with TestClient(app) as other:
            self.assertEqual(other.get("/api/me/progress").json(),
                             {"attempts": 0, "correct": 0, "solved": 0})

    def test_bad_attempt_is_not_saved(self):
        valid = {"exercise_id": 1, "answer": "b"}
        for change in [{"user_id": 15}, {"correct": True}, {"answer": "x"}, {"exercise_id": 9}]:
            response = self.student.post("/api/attempts", json={**valid, **change})
            self.assertEqual(response.status_code, 422)
        self.assertEqual(self.student.get("/api/me/progress").json()["attempts"], 0)

    def test_profile(self):
        profile = {"goal": "travel", "display_name": "Rook", "native_language": "Русский",
                   "english_level": "B1", "study_frequency": "3 раза в неделю", "interests": ["music", "sport"]}
        self.assertEqual(self.student.put("/api/me", json=profile).status_code, 200)
        self.assertEqual(self.student.get("/api/me").json(), profile)
        with TestClient(app) as other:
            self.assertEqual(other.get("/api/me").json(), {})

    def test_guest_placement_preserves_profile(self):
        route = "/api/me/placement"
        profile = {"goal": "travel", "interests": ["music"], "english_level": "B2"}
        self.student.put("/api/me", json=profile)
        quiz = self.student.get(route).json()
        body = {"version": quiz["version"], "answers": [{"id": q["id"], "answer": None} for q in quiz["questions"]]}
        self.assertEqual(self.student.post(route, json=body).json()["level"], "A1")
        self.assertEqual(self.student.get("/api/me").json(), {**profile, "english_level": "A1"})
        self.assertEqual(self.student.get("/parts/placement_source.py").status_code, 404)

    def test_practice_sections(self):
        with patch("parts.vocabulary.get_words", return_value={"cards": []}):
            self.assertEqual(self.student.get("/api/vocabulary").json()["cards"], [])
        self.assertTrue(self.student.get("/api/speaking").json()["line"])
        game = self.student.get("/api/games/round").json()
        self.assertEqual(len(game["pairs"]), 5)
        self.assertEqual(len(game["letters"]), 5)

    def test_static_files(self):
        for page in ("index", "lesson", "start", "vocabulary", "speaking", "games"):
            response = self.student.get("/" + page + ".html")
            self.assertEqual(response.status_code, 200)
            self.assertIn("src/api.js", response.text)
        for path in ("/app.py", "/parts/course.py", "/.git/config", "/dictionary.db"):
            self.assertEqual(self.student.get(path).status_code, 404)
