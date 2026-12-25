"""python -B -m unittest discover -s tests -p test_lesson_builder_history.py"""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app import db
from lessons import lesson_builder
from lessons.lesson_builder import LessonBuilder
from vocabulary import db_Vocabulary

CARDS = [
    ("dog", "собака"), ("cat", "кошка"), ("fox", "лиса"),
    ("owl", "сова"), ("bird", "птица"),
]


class LessonHistoryTest(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(db, "DB_PATH", directory / "app.sqlite3"))
        self.enterContext(patch.object(db_Vocabulary, "__file__", str(directory / "db_Vocabulary.py")))
        db.init_db()
        with db.get_connection() as conn:
            conn.executemany("INSERT INTO users (login_hash,password_hash) VALUES (?,?)",
                             [("first", "x"), ("second", "x")])
        db_Vocabulary.init(1)
        with closing(db_Vocabulary.get_conn()) as conn, conn:
            conn.executemany(
                "INSERT INTO cards(user_id,word,translation,frequency_rank) VALUES (1,?,?,40)",
                CARDS,
            )

        self.enterContext(patch("vocabulary.words.get_related", return_value=[]))
        self.enterContext(patch("vocabulary.words._word_details", return_value=(40, "test", "пример")))
        self.ask = self.enterContext(patch.object(lesson_builder, "ask", side_effect=self.topic))
        # Собираем настоящие упражнения, заменяем только ответы внешних сервисов.
        self.exercises = {}
        for module, replies in {
            "words": [
                {"sentence": "My ___ barks.", "target_word": "dog", "words": ["dog", "cat", "fox"], "answer": 0},
                {"words": [w for w, _ in CARDS], "translation": [t for _, t in CARDS], "answer": list(range(5))},
            ],
            "grammar": [
                {"sentence_with_error": "We is here.", "correct_sentence": "We are here."},
                {"sentences": ["She runs.", "She run.", "She running."], "answer": 0},
            ],
            "reading": [
                {"text": "My dog runs.", "headlines": ["Dog", "Cat"], "correct_headline_index": 0},
                {"text": "My dog runs.", "statements": ["It runs."], "answers": [1]},
            ],
            "writing": [
                {"russian_sentence": "У меня есть кошка.", "correct_english": "I have a cat."},
                {"task": "Опиши питомца.", "example_text": "My cat is funny."},
            ],
        }.items():
            self.exercises[module] = self.enterContext(patch(
                f"lessons.{module}.ask", side_effect=[json.dumps(reply) for reply in replies] * 4
            ))

    @staticmethod
    def topic(prompt):
        if "Сгенерируй" in prompt:
            return '[]'
        if "грамматическую тему" in prompt:
            return "past simple"
        return "video games"

    def count_lessons(self):
        with db.get_connection() as conn:
            return conn.execute("SELECT COUNT(*) FROM lessons").fetchone()[0]

    def test_round_trip_and_reused_builder(self):
        builder = LessonBuilder(1)
        first = builder.build_lesson()
        self.assertEqual(len(first["exercises"]), 8)
        self.assertEqual(first["exercises"][0]["data"]["display"], "собака")
        self.assertEqual(self.ask.call_count, 3)  # Тема, грамматика и недостающие слова.
        with db.get_connection() as conn:
            row = conn.execute("SELECT * FROM lessons WHERE user_id = 1").fetchone()
            self.assertEqual(first["id"], row["id"])
            self.assertEqual(first["lesson_id"], f"lesson_{row['id']}")
            self.assertEqual(row["vocab_topic"], first["vocab_topic"])
            self.assertEqual(row["grammar_topic"], first["grammar_topic"])
            self.assertEqual(json.loads(row["words_used"]), first["words"])
            self.assertEqual(json.loads(row["exercises"]), first["exercises"])
            self.assertTrue(row["started_at"])
            self.assertIsNone(row["completed_at"])
            conn.execute("UPDATE users SET english_level='B1' WHERE id=1")
        second = builder.build_lesson()
        self.assertEqual(second["level"], "B1")
        self.assertNotEqual(first["vocab_topic"], second["vocab_topic"])
        self.assertNotEqual(first["grammar_topic"], second["grammar_topic"])
        self.assertEqual(builder.context["previous_vocab_topics"], [first["vocab_topic"]])
        self.assertEqual(LessonBuilder(2).context["previous_vocab_topics"], [])
        self.assertEqual(self.count_lessons(), 2)

    def test_due_grammar_can_repeat(self):
        builder = LessonBuilder(1)
        first = builder.build_lesson()
        with db.get_connection() as conn:
            conn.execute(
                "INSERT INTO grammar_progress(user_id,topic,next_review_at) VALUES (1,?,'2001-01-01')",
                (first["grammar_topic"],),
            )
        second = builder.build_lesson()
        self.assertEqual(second["grammar_topic"], first["grammar_topic"])
        self.assertNotEqual(second["vocab_topic"], first["vocab_topic"])

    def test_new_and_related_words(self):
        with closing(db_Vocabulary.get_conn()) as conn, conn:
            conn.execute("""INSERT INTO relatives(user_id,word,translation,frequency_rank)
                            VALUES (1,'bear','медведь',80)""")
        self.ask.side_effect = ["travel", "past simple", '["", "fox", "fish", "fish"]']
        result = LessonBuilder(1).build_lesson()
        pairs = {word["word"]: word["translation"] for word in result["words"]}
        self.assertEqual(pairs, {**dict(CARDS), "bear": "медведь", "fish": "пример"})

    def test_related_service_timeout_does_not_discard_new_card(self):
        self.ask.side_effect = ["travel", "past simple", '["fish"]']
        with patch("vocabulary.words.get_related", side_effect=TimeoutError), self.assertLogs(level="WARNING"):
            result = LessonBuilder(1).build_lesson()
        self.assertIn({"word": "fish", "translation": "пример"}, result["words"])
        self.assertEqual(self.count_lessons(), 1)

    def test_single_successful_task_is_not_a_lesson(self):
        for ask in self.exercises.values():
            ask.side_effect = None
            ask.return_value = "malformed"
        self.exercises["writing"].side_effect = [
            "malformed",
            json.dumps({"task": "Опиши питомца.", "example_text": "My cat is funny."}),
        ]
        with self.assertLogs(level="WARNING"):
            result = LessonBuilder(1).build_lesson()
        self.assertIsNone(result["lesson_id"])
        self.assertEqual(self.count_lessons(), 0)

    def test_empty_or_failed_lesson_is_not_saved(self):
        self.assertEqual(LessonBuilder(2).build_lesson()["exercises"], [])
        with patch.object(lesson_builder, "write_about_topic", side_effect=RuntimeError("unavailable")):
            with self.assertRaises(RuntimeError):
                LessonBuilder(1).build_lesson()
        for ask in self.exercises.values():
            ask.side_effect = None
            ask.return_value = "malformed"
        with self.assertLogs(level="WARNING"):
            self.assertEqual(LessonBuilder(1).build_lesson()["exercises"], [])
        self.assertEqual(self.count_lessons(), 0)


if __name__ == "__main__":
    unittest.main()
