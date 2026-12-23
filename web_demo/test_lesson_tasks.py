"""Проверка всех форматов без запросов к модели и без рабочей базы."""
import json
from pathlib import Path
import unittest

from parts.lesson_tasks import check, normalize, public


SAMPLE = Path(__file__).parent / "parts" / "sample_lesson.json"


class LessonTasksTests(unittest.TestCase):
    def setUp(self):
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
                result = check(saved, correct)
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
        self.assertEqual([(g["key"], g["is_correct"]) for g in result["observations"]],
                         [("level", False), ("game", False), ("score", True), ("play", True), ("character", True)])

    def test_wrong_and_malformed_answers(self):
        for i, wrong in enumerate(["c", "d", list("abcde"), "She didn’t went to school yesterday.",
                                   "b", "a", ["b", "d"], "I don't play video games.", "hi " * 41]):
            self.assertFalse(check(self.tasks[i], wrong)["correct"])
        for i, value in [(0, ""), (0, ["a"]), (0, "x"), (2, []), (2, list("abcdd")), (2, "abcde"),
                         (2, list("abcd")), (3, "  "), (6, ["b", "b"]), (6, [1, 2]), (7, []), (8, None)]:
            with self.subTest(task=i, value=value), self.assertRaises(ValueError):
                check(self.tasks[i], value)

    def test_writing_counts_only_english_words(self):
        task = self.tasks[-1]
        for n in (19, 20, 40, 41):
            answer = "I’m learning well-known phrases " + "word " * (n - 4)
            self.assertEqual(check(task, answer)["correct"], 20 <= n <= 40)
        self.assertFalse(check(task, "поезд " * 22)["correct"])
        self.assertNotIn(task["solution"], check(task, "too short")["feedback"])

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
