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
        wrong, skipped = result["mistakes"]
        self.assertEqual(wrong["id"], first["id"])
        self.assertEqual(wrong["selected"], first["options"][self.answers[first["id"]]])
        self.assertEqual(wrong["correct"], first["options"][first["correct"]])
        self.assertEqual(skipped["id"], second["id"])
        self.assertIsNone(skipped["selected"])
        self.answers[third["id"]] = None
        self.assertEqual(self.submit()["level"], "B2")
        self.assertEqual(self.client.get("/api/me/progress").json()["attempts"], 0)

    def test_level_uses_checker_verdict(self):
        with patch.object(checking, "exact", return_value=False):
            result = self.submit()
        self.assertEqual(result["level"], "A1")
        self.assertTrue(all(block["correct"] == 0 for block in result["by_level"].values()))
        self.assertEqual(len(result["mistakes"]), len(placement.TEST))

    def test_review_only_after_submission_and_only_for_current_mistakes(self):
        test = placement.TEST
        self.assertEqual(set(placement.EXPLANATIONS), {q["question"] for q in test})
        correct = self.answers.copy()
        self.answers = dict.fromkeys(correct)
        review = self.submit()["mistakes"]
        self.assertEqual(len(review), 40)
        for q, item in zip(test, review):
            with self.subTest(question=q["id"]):
                self.assertEqual(item["id"], q["id"])
                self.assertEqual(item["level"], q["level"])
                self.assertEqual(item["question"], q["question"])
                self.assertIsNone(item["selected"])
                self.assertEqual(item["correct"], q["options"][q["correct"]])
                self.assertIn(item["correct"].casefold(), item["explanation"].casefold())
        page = self.client.get(self.url).json()
        self.assertEqual(set(page), {"questions", "version"})
        for q in page["questions"]:
            self.assertEqual(set(q), {"id", "question", "options"})
        self.answers = correct
        self.assertEqual(self.submit()["mistakes"], [])
