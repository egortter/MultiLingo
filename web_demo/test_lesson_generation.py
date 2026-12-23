"""Проверки генератора без сетевых обращений."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch

from parts import lesson_generation as generator, lesson_tasks


class PersonalGeneration(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE users(id,english_level,learning_goal);
            INSERT INTO users VALUES (7,'A2','study'),(8,'B1','work');
            CREATE TABLE interests(user_id,name,priority);
            INSERT INTO interests VALUES (7,'games',1),(8,'music',2),(7,'private',3);
            CREATE TABLE goals(user_id,item_type,item_key,display,priority,wrong_count,status,next_review_at);
            INSERT INTO goals VALUES
            (7,'topic','lesson:101','Activity',1,0,'learning',NULL),
            (7,'word','level','уровень',1,0,'learning',NULL),
            (7,'word','wait','ждать',1,0,'learning','2999-01-01'),
            (8,'word','song','песня',1,0,'needs_review',NULL);
        """)

    def test_only_due_items_of_one_student(self):
        with closing(generator.snapshot(self.db, 7)) as db:
            self.assertEqual(list(map(tuple, db.execute("SELECT * FROM users"))), [(1, "A2", "study")])
            self.assertEqual(list(map(tuple, db.execute("SELECT * FROM interests"))), [(1, "games", 1)])
            self.assertEqual([r[0] for r in db.execute("SELECT item_key FROM goals")], ["level"])

    def test_lesson_builder(self):
        sample = json.loads((Path(__file__).parent / "parts/sample_lesson.json").read_text(encoding="utf-8"))
        words = [{"item_key": w["word"], "display": w["translation"]} for w in sample["words"]]
        responses = iter(["video_games", "past_simple", json.dumps(words),
                          *(json.dumps(row["data"]) for row in sample["exercises"])])
        prompts = []

        def request(prompt):
            prompts.append(prompt)
            return next(responses)

        lesson = lesson_tasks.normalize(generator.generate(lambda: self.db, 7, request=request))
        self.assertEqual((lesson["level"], lesson["topic"]), ("A2", "Video games"))
        self.assertIn("games", prompts[0])
        self.assertIn("study", prompts[-1])
        self.assertNotIn("private", " ".join(prompts))
        self.assertEqual(len(prompts), 12)
        self.assertEqual(len(lesson["exercises"]), 9)

    def test_retry_numbered_placeholders_before_building_tasks(self):
        self.db.execute("UPDATE users SET english_level='B1' WHERE id=7")
        sample = json.loads((Path(__file__).parent / "parts/sample_lesson.json").read_text(encoding="utf-8"))
        words = [{"item_key": w["word"], "display": w["translation"]} for w in sample["words"]]
        invalid = [dict(w, item_key=f"word{i}") for i, w in enumerate(words)]
        replies = iter(["video_games", "past_simple", json.dumps(invalid), json.dumps(words),
                        *(json.dumps(row["data"]) for row in sample["exercises"])])
        prompts = []

        def request(prompt):
            prompts.append(prompt)
            return next(replies)

        with patch.object(generator.time, "sleep"), self.assertLogs(level="WARNING"):
            raw = generator.generate(lambda: self.db, 7, request=request)
        self.assertIn("B1", prompts[2])
        self.assertEqual(prompts[2], prompts[3])
        self.assertNotIn("word1", prompts[2])
        self.assertNotIn("индексы", prompts[2])
        self.assertNotIn("word0", prompts[4])
        self.assertEqual(len(prompts), 13)
        self.assertEqual(lesson_tasks.normalize(raw)["level"], "B1")
        self.assertEqual(raw["words"], sample["words"])

    def test_gateway_failure_has_a_limit(self):
        with patch.object(generator.time, "sleep"), self.assertLogs(level="WARNING"):
            with patch.object(generator, "gateway", side_effect=generator.Unavailable()) as request:
                result = generator.generate(lambda: self.db, 7, request=request)
                self.assertEqual(request.call_count, 4)
                self.assertEqual(result["exercises"], [])
