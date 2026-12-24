"""Курс из ветки lessons. Генератор, сеть и база не нужны."""
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app


class CourseTests(unittest.TestCase):
    def setUp(self):
        self.gateway = self.enterContext(patch("parts.lesson_generation.gateway",
                                               return_value='{"grammar_score":90,"meaning_score":90,"errors":[]}'))
        self.student = TestClient(app)
        self.addCleanup(self.student.close)

    def course(self):
        return self.student.get("/api/course").json()

    def submit(self, number, answer, status=200):
        response = self.student.post("/api/attempts", json={"exercise_id": number, "answer": answer,
                                                            "ai_check": number in (110, 111)})
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def test_all_exercises_and_progress(self):
        tasks = self.course()
        answers = {
            101: "b", 102: "c", 103: ["d", "e", "a", "c", "b"], 104: " BUSINESS ",
            105: "We were  waiting for the train when it started to snow",
            106: "a", 107: "If it rains tomorrow we’ll stay at home.",
            108: "b", 109: ["e", "a", "d"], 110: "Our destination is London.",
            111: ("I like drawing pictures of birds. I started last year when I found "
                  "a sketchbook in my room and took it to the park."),
        }
        self.assertEqual([task["exercise_id"] for task in tasks], list(answers))
        self.assertEqual([task["section"] for task in tasks],
                         ["Слова"] * 4 + ["Грамматика"] * 3 + ["Чтение"] * 2 + ["Письмо"] * 2)
        self.assertEqual(len(tasks[2]["words"]), 5)
        self.assertEqual(len(tasks[2]["choices"]), 5)
        for task in tasks:
            with self.subTest(task=task["title"]):
                self.assertFalse({"solution", "correct", "explanation"} & task.keys())
                self.assertFalse(task["solved"])
                number = task["exercise_id"]
                result = self.submit(number, answers[number])
                self.assertTrue(result["correct"], result["feedback"])
                self.assertTrue(result["feedback"])
        self.assertTrue(all(task["solved"] for task in self.course()))
        self.gateway.assert_called_once()
        self.assertEqual(self.submit(101, "b")["progress"], {"attempts": 12, "correct": 12, "solved": 11})
        with TestClient(app) as other:
            self.assertFalse(any(task["solved"] for task in other.get("/api/course").json()))

    def test_hide_from_fixed_vocabulary_tasks_and_reject_old_answers(self):
        with patch("app.vocabulary.hidden_words", return_value={"address", "arrival", "hotel", "business"}):
            self.assertEqual([task["exercise_id"] for task in self.course()], list(range(105, 112)))
            self.submit(104, "business", 422)
            self.assertEqual(self.student.get("/api/me/progress").json()["attempts"], 0)
        self.assertEqual(len(self.course()), 11)

    def test_mistakes_and_old_example_do_not_complete_the_course(self):
        self.submit(1, "b")
        self.gateway.return_value = '{"verdict":"meaning_error","hint":"Say whose destination this is."}'
        for number, answer in [
            (101, "a"), (103, ["e", "d", "a", "c", "b"]), (104, "bussiness"),
            (105, "We was waiting"), (109, ["a", "d"]), (109, ["a", "b", "d", "e"]),
            (110, "London"),
        ]:
            result = self.submit(number, answer)
            self.assertFalse(result["correct"])
            self.assertTrue(result["feedback"])
        self.assertFalse(any(task["solved"] for task in self.course()))

    def test_malformed_answers_do_not_create_attempts(self):
        for number, answer in [
            (0, "a"), (999, "a"), (1, ["b"]), (101, ["b"]), (102, "e"),
            (103, ["a", "b"]), (103, ["a", "a", "b", "c", "d"]), (104, ["business"]),
            (105, "   "), (109, "ade"), (109, []), (109, ["a", "d", "a", "e"]),
            (109, ["z"]), (110, "x" * 1001), (111, 21),
        ]:
            with self.subTest(number=number):
                self.submit(number, answer, 422)
        self.assertEqual(self.student.get("/api/me/progress").json()["attempts"], 0)

    def test_feedback_preserves_text_rules_and_multiple_accepted_answers(self):
        for answer in ("Our destination is London.", "Our destination’s London!"):
            self.assertTrue(self.submit(110, answer)["correct"])
        self.gateway.assert_not_called()
        self.gateway.return_value = '{"verdict":"language_error","hint":"Use a verb."}'
        self.assertFalse(self.submit(110, "Our destination s London")["correct"])
        self.assertEqual(self.student.get("/api/me/progress").json(),
                         {"attempts": 3, "correct": 2, "solved": 1})

    def test_free_translation_without_prescribed_words(self):
        task, = [item for item in self.course() if item.get("translation")]
        self.assertEqual(task["exercise_id"], 110)
        self.assertEqual(task["passage"], "Наш пункт назначения — Лондон.")
        self.assertNotIn("destination", task["question"].lower())
        self.assertNotIn("solution", task)
        answer = "The destination for our trip is London."
        self.gateway.return_value = '{"verdict":"accept","hint":""}'
        result = self.submit(110, answer)
        self.assertTrue(result["correct"])
        self.assertEqual(result["progress"], {"attempts": 1, "correct": 1, "solved": 1})
        self.gateway.assert_called_once()
        for text in (task["passage"], "Our destination is London.", answer):
            self.assertIn(text, self.gateway.call_args.args[0])

    def test_common_paraphrases_stay_available_without_a_connection(self):
        for answer in ("We're heading to London.", "We are going to London!",
                       "London is our destination.", "London is where we’re going."):
            self.assertTrue(self.submit(110, answer)["correct"])
        self.gateway.assert_not_called()

    def test_writing_counts_english_words_only(self):
        for count, expected in [(19, False), (20, True), (40, True), (41, False)]:
            answer = "It's my well-known " + "hobby " * (count - 3) + "123 — ... "
            result = self.submit(111, answer, 200 if expected else 422)
            if expected:
                self.assertTrue(result["correct"])
            self.assertIn(str(count), result["feedback" if expected else "detail"])
        self.submit(111, "текст " * 22, 422)
        self.assertEqual(self.gateway.call_count, 2)
        self.assertEqual(self.student.get("/api/me/progress").json()["attempts"], 2)
        self.assertTrue(self.course()[-1]["solved"])
