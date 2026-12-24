"""Проверка вариантов теста уровня и границы C1 без записи в базу аккаунтов."""
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app
from parts import checking, placement


class PlacementTests(unittest.TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(app))
        self.url = "/api/me/placement"
        self.version = self.client.get(self.url).json()["version"]
        self.answers = {q["id"]: q["correct"] for q in placement.TEST}

    def submit(self):
        answers = [{"id": number, "answer": value} for number, value in reversed(self.answers.items())]
        response = self.client.post(self.url, json={"version": self.version, "answers": answers})
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_wrong_choice_and_unknown_count_toward_total(self):
        first, second, third = [q for q in placement.TEST if q["level"] == "C1"][:3]
        self.answers[first["id"]] = next(k for k in first["options"] if k != first["correct"])
        self.answers[second["id"]] = None
        with patch.object(checking, "exact", wraps=checking.exact) as check:
            result = self.submit()
        self.assertEqual(check.call_count, len(placement.TEST))
        check.assert_any_call(second["id"], "grammar", "", second["correct"])
        self.assertEqual(result["by_level"]["C1"], {"total": 5, "correct": 3})
        self.assertEqual(result["level"], "C1")
        self.answers[third["id"]] = None
        self.assertEqual(self.submit()["level"], "B2")
        self.assertEqual(self.client.get("/api/me/progress").json()["attempts"], 0)

    def test_level_uses_checker_verdict(self):
        with patch.object(checking, "exact", return_value=False):
            result = self.submit()
        self.assertEqual(result["level"], "A1")
        self.assertTrue(all(block["correct"] == 0 for block in result["by_level"].values()))
