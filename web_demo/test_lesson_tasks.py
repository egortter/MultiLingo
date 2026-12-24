"""Проверка всех форматов без запросов к модели и без рабочей базы."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from parts.lesson_tasks import check, normalize, public


SAMPLE = Path(__file__).parent / "parts" / "sample_lesson.json"


class LessonTasksTests(unittest.TestCase):
    def setUp(self):
        self.gateway = self.enterContext(patch("parts.lesson_generation.gateway",
                                               return_value='{"grammar_score":90,"meaning_score":90,"errors":[]}'))
        self.raw = json.loads(SAMPLE.read_text(encoding="utf-8"))
        self.lesson = normalize(self.raw)
        self.tasks = self.lesson["exercises"]

    def test_external_contract_and_solutions(self):
        self.assertEqual(self.lesson["topic"], "Video games")
        self.assertEqual(self.lesson["grammar"], "Past simple")
        self.assertEqual(self.lesson["level"], "A2")
        self.assertEqual(len(self.tasks), 9)
        expected = ["b", "b", ["b", "e", "c", "a", "d"], "She DID NOT go to school yesterday!",
                    "c", "b", ["e", "b", "d"], " I play video games in the evenings. ", "word " * 20]
        for i, (task, correct) in enumerate(zip(self.tasks, expected), start=1):
            with self.subTest(number=i):
                saved = json.loads(json.dumps(task))
                view = public(saved)
                self.assertEqual(view["exercise_id"], i)
                self.assertTrue({"kind", "question", "section_label", "title"} <= set(view))
                self.assertFalse({"goals", "solution", "answer", "explanation", "solved"} & set(view))
                for choice in view.get("choices", []):
                    self.assertEqual(set(choice), {"id", "text"})
                result = check(saved, correct, ai_check=saved["kind"] == "writing")
                self.assertTrue(result["correct"])
                self.assertTrue(all(g["is_correct"] for g in result["observations"]))
                self.assertEqual(result["activity_type"], view["section_label"].lower())

    def test_goal_keys_come_from_actual_word_or_topic(self):
        self.assertEqual(check(self.tasks[0], "c")["observations"], [
            {"item_type": "word", "key": "level", "display": "уровень", "is_correct": False}])
        self.assertEqual(check(self.tasks[1], "b")["observations"], [
            {"item_type": "word", "key": "carrot", "display": "морковь", "is_correct": True}])
        for i, kind, key in [(4, "grammar", "past_simple"), (5, "topic", "video_games")]:
            goal, = check(self.tasks[i], "a")["observations"]
            self.assertEqual((goal["item_type"], goal["key"], goal["is_correct"]), (kind, key, False))

    def test_pairs_report_each_word_separately(self):
        result = check(self.tasks[2], ["e", "b", "c", "a", "d"])
        self.assertFalse(result["correct"])
        self.assertIn("3 of 5", result["feedback"])
        self.assertIn("level, game", result["feedback"])
        self.assertNotIn("score", result["feedback"])
        self.assertEqual([(g["key"], g["is_correct"]) for g in result["observations"]],
                         [("level", False), ("game", False), ("score", True), ("play", True), ("character", True)])

    def test_explanation_survives_storage_and_only_appears_after_a_mistake(self):
        for i, wrong, field in [(1, "a", "explanation"), (3, "She didn't went", "error_explanation"),
                                (4, "b", "explanation")]:
            with self.subTest(index=i):
                task = json.loads(json.dumps(self.tasks[i]))
                rule = self.raw["exercises"][i]["data"][field]
                self.assertNotIn(rule, str(public(task)))
                self.assertNotIn(rule, check(task, task["solution"])["feedback"])
                result = check(task, wrong)
                self.assertFalse(result["correct"])
                self.assertIn(rule, result["feedback"])
                self.assertNotIn(rule, str(result["observations"]))

    def test_optional_reason_does_not_break_valid_tasks(self):
        data = self.raw["exercises"][3]["data"]
        for reason in (None, {}, "", "  ", ["go"], "go " * 170, "go\x00", "<b>go</b>", "go https://example.org"):
            with self.subTest(reason=reason):
                data["error_explanation"] = reason
                tasks = normalize(self.raw)["exercises"]
                self.assertEqual(len(tasks), 9)
                self.assertNotIn("explanation", tasks[3])
                self.assertIn("didn't go", check(tasks[3], data["sentence_with_error"])["feedback"])
        data["error_explanation"] = "После didn’t\nнужна начальная форма."
        task = normalize(self.raw)["exercises"][3]
        self.assertIn("После didn’t нужна", check(task, "She didn’t went")["feedback"])

    def test_hints_for_previous_lessons_without_explanations(self):
        for task in self.tasks:
            task.pop("explanation", None)
        for i, answer, clue in [(0, "a", "уровень"), (1, "c", "морковь"), (4, "b", "Past simple"),
                                (5, "a", "main idea"), (6, ["a", "b"], "keyboard"),
                                (6, ["d", "b"], "another statement"), (3, "She did not", "didn't go"),
                                (3, "She didn't go to school yesterday here", "extra words"),
                                (3, "They play", "“She”")]:
            with self.subTest(answer=answer):
                result = check(self.tasks[i], answer)
                self.assertFalse(result["correct"])
                self.assertIn(clue, result["feedback"])
        task = dict(self.tasks[3], solution="We didn't visit London last year.")
        self.assertIn("visit London", check(task, "We did not visit Paris last year.")["feedback"])

    def test_translation_in_saved_lesson_with_different_number(self):
        task = dict(self.tasks[7], exercise_id=4)
        self.assertTrue(public(task)["translation"])
        self.assertNotIn("solution", public(task))
        self.assertNotIn("translation", public(self.tasks[3]))
        with self.assertRaises(ValueError):
            check(self.tasks[3], "Some other answer", ai_check=True)
        for flag in (True, False):
            self.assertTrue(check(task, "I play video games in the evenings!", ai_check=flag)["correct"])
        alternative = "In the evenings, I play video games."
        with self.assertRaises(HTTPException) as stale:
            check(task, alternative)
        self.assertEqual(stale.exception.status_code, 409)
        self.gateway.assert_not_called()
        self.gateway.return_value = '{"verdict":"accept","hint":""}'
        result = check(task, alternative, ai_check=True)
        self.assertTrue(result["correct"])
        self.assertTrue(result["observations"][0]["is_correct"])
        self.gateway.assert_called_once()
        prompt = self.gateway.call_args.args[0]
        self.assertEqual(json.loads(prompt.splitlines()[-1]),
                         {"source": task["passage"], "example": task["solution"], "answer": alternative})
        self.gateway.return_value = '{"verdict":"meaning_error","hint":"Check the negative."}'
        result = check(task, "I don't play video games.", ai_check=True)
        self.assertFalse(result["correct"])
        self.assertFalse(result["observations"][0]["is_correct"])
        self.assertIn("Check the negative.", result["feedback"])

    def test_wrong_and_malformed_answers(self):
        for i, wrong in enumerate(["c", "d", list("abcde"), "She didn’t went to school yesterday.",
                                   "b", "a", ["b", "d"]]):
            self.assertFalse(check(self.tasks[i], wrong)["correct"])
        for i, value in [(0, ""), (0, ["a"]), (0, "x"), (2, []), (2, list("abcdd")), (2, "abcde"),
                         (2, list("abcd")), (3, "  "), (6, ["b", "b"]), (6, [1, 2]), (7, []), (8, None)]:
            with self.subTest(task=i, value=value), self.assertRaises(ValueError):
                check(self.tasks[i], value)

    def test_writing_counts_only_english_words(self):
        task = self.tasks[-1]
        for n in (20, 40):
            answer = "I’m learning well-known phrases " + "word " * (n - 4)
            self.assertTrue(check(task, answer, ai_check=True)["correct"])
        for answer in ("hi " * 19, "hi " * 41, "поезд " * 22):
            with self.assertRaises(HTTPException) as error:
                check(task, answer, ai_check=True)
            self.assertEqual(error.exception.status_code, 422)
            self.assertNotIn(task["solution"], error.exception.detail)
        self.assertEqual(self.gateway.call_count, 2)

    def test_untrusted_fields_stay_out_of_feedback_and_public_tasks(self):
        row = self.raw["exercises"][4]["data"]
        row.update(explanation="Wrong option number", item_key="lesson:101", extra="Hidden key")
        task = normalize(self.raw)["exercises"][4]
        self.assertNotIn("Wrong option number", check(task, "b")["feedback"])
        self.assertNotIn("lesson:101", str(task))
        self.assertNotIn("Hidden key", str(public(task)))

    def test_ignore_inconsistent_model_outputs_and_renumber(self):
        for index, key, value in [
            (0, "answer", -1), (0, "answer", True), (0, "target_word", "score"), (1, "answer", 4),
            (2, "answer", [1, 2, 3, 4, 5]), (2, "answer", [0] * 5), (2, "answer", list(range(5))),
            (4, "sentences", ["x", "x", "x"]), (5, "text", ""), (6, "answers", [0, 0, 0, 0, 0]),
            (7, "correct_english", None), (8, "task", {}),
        ]:
            with self.subTest(index=index, key=key, value=value):
                raw = json.loads(json.dumps(self.raw))
                raw["exercises"][index]["data"][key] = value
                tasks = normalize(raw)["exercises"]
                self.assertEqual([task["exercise_id"] for task in tasks], list(range(1, 9)))
                self.assertNotIn(self.tasks[index]["title"], [task["title"] for task in tasks])

    def test_reject_empty_and_incomplete_lessons(self):
        for raw in [None, {}, {"exercises": []}, dict(self.raw, vocab_topic="lesson:101"),
                    dict(self.raw, exercises=self.raw["exercises"][:3] * 3)]:
            with self.assertRaises(ValueError):
                normalize(raw)
