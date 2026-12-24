"""Проверки генератора без сетевых обращений."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch

from parts import lesson_generation as generator, lesson_tasks, personal_lessons, word_store


class PersonalGeneration(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE users(id INTEGER PRIMARY KEY,english_level,learning_goal);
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
        word_store.initialize(self.db)

    def hide(self, *words):
        self.db.executemany("INSERT INTO cards(user_id,word,frequency_rank,easy_factor) VALUES (7,?,1,1e9)",
                            [(word,) for word in words])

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
        self.assertEqual(sum("процитируй" in p for p in prompts), 3)
        task = lesson["exercises"][3]
        self.assertIn("base form", lesson_tasks.check(task, task["passage"])["feedback"])

    def test_hidden_words_in_goals_and_model_suggestions(self):
        self.hide("WIN", "carrot", "don't")
        self.db.execute("INSERT INTO goals VALUES (7,'word','win','победить',1,0,'learning',NULL)")
        with closing(generator.snapshot(self.db, 7)) as db:
            self.assertEqual([r[0] for r in db.execute("SELECT item_key FROM goals")], ["level"])
        sample = json.loads((Path(__file__).parent / "parts/sample_lesson.json").read_text(encoding="utf-8"))
        words = [{"item_key": w["word"], "display": w["translation"]} for w in sample["words"]]
        words.append({"item_key": "Don’t", "display": "не делай"})
        # Отдельный ответ модели может предложить скрытое лишнее слово вне глоссария.
        tasks = [row["data"] for row in sample["exercises"]]
        tasks.insert(2, dict(tasks[1], words=["controller", "bread", "level", "game"],
                             translation=["контроллер", "хлеб", "уровень", "игра"]))
        responses = iter(["video_games", "past_simple", json.dumps(words), *map(json.dumps, tasks)])
        with patch.object(generator.time, "sleep"):
            raw = generator.generate(lambda: self.db, 7, request=lambda prompt: next(responses))
        lesson = lesson_tasks.normalize(raw)
        self.assertEqual([w["word"] for w in lesson["words"]],
                         ["game", "play", "level", "character", "score", "controller"])
        self.assertEqual(lesson["exercises"][1]["goals"][0]["key"], "bread")

    def test_hide_in_ready_lesson_preserves_ids_progress_and_next_lesson(self):
        self.db.row_factory = sqlite3.Row
        self.db.execute("CREATE TABLE attempts(id INTEGER PRIMARY KEY,user_id,score)")
        personal_lessons.initialize(self.db)
        sample = json.loads((Path(__file__).parent / "parts/sample_lesson.json").read_text(encoding="utf-8"))
        for lid, uid, previous in [(1, 7, None), (2, 7, 1), (3, 8, None)]:
            self.db.execute("""INSERT INTO personal_lessons(id,user_id,source,status,previous_lesson_id)
                               VALUES (?,?,'generated','building',?)""", (lid, uid, previous))
            personal_lessons.save_lesson(self.db, lid, uid, lesson_tasks.normalize(sample))

        def solve(lid, number):
            attempt = self.db.execute("INSERT INTO attempts(user_id,score) VALUES (7,1)")
            self.db.execute("INSERT INTO lesson_attempts VALUES (?,?,7,?)", (attempt.lastrowid, lid, number))

        solve(1, 1)
        solve(1, 4)
        self.hide("level")
        first = personal_lessons.list_lessons(self.db, 7, True)["lessons"][0]
        self.assertEqual((first["id"], first["solved"], first["total"]), (1, 1, 6))
        self.assertNotIn("level", [row["word"] for row in first["words"]])
        tasks = personal_lessons.load(self.db, 7, 1)["exercises"]
        self.assertEqual([t["exercise_id"] for t in tasks], list(range(4, 10)))
        self.assertIn("level", tasks[2]["passage"])
        self.assertEqual(len(personal_lessons.load(self.db, 8, 3)["exercises"]), 9)
        for number in range(5, 10):
            solve(1, number)
        self.assertEqual(personal_lessons.list_lessons(self.db, 7, True)["lessons"][0]["id"], 2)
        self.db.execute("""INSERT INTO personal_lessons(user_id,source,status,level,previous_lesson_id)
                           VALUES (7,'generated','queued','A2',2)""")
        self.db.execute("UPDATE cards SET easy_factor=2.5 WHERE user_id=7 AND word='level'")
        self.assertEqual(personal_lessons.list_lessons(self.db, 7, True)["lessons"][0]["id"], 2)
        self.assertEqual(len(personal_lessons.load(self.db, 7, 2)["exercises"]), 9)
        self.assertEqual(personal_lessons.summary(self.db, 7, 1)["solved"], 7)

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
