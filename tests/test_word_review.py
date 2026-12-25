import runpy
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

import vocabulary.word_review as word_review
from vocabulary.word_review import update_easy_factor


class WordReviewTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE cards(user_id,word,frequency_rank,easy_factor,repetitions,interval,
                               reviewed_at,next_due_at);
            INSERT INTO cards VALUES(1,'planet',50,2.5,0,0,NULL,NULL);
            INSERT INTO cards VALUES(2,'planet',10,1e9,0,0,NULL,'9999-12-31');
        """)

    def rate(self, value):
        self.assertTrue(update_easy_factor(self.db, 1, "planet", value))
        ef, count, days, last, due = self.db.execute("""
            SELECT easy_factor, repetitions, interval, reviewed_at, next_due_at
            FROM cards WHERE user_id=1
        """).fetchone()
        self.assertEqual((datetime.fromisoformat(due) - datetime.fromisoformat(last)).days, days)
        return round(ef, 5), count, days

    def test_intervals_and_reset(self):
        self.assertEqual(self.rate(4), (2.6, 1, 1))
        self.assertEqual(self.rate(4), (2.7, 2, 5))
        self.assertEqual(self.rate(4), (2.8, 3, 12))
        self.assertEqual(self.rate(1), (2.48, 0, 1))
        for _ in range(10):
            self.rate(1)
        self.assertEqual(self.rate(1), (1.3, 0, 1))

    def test_middle_ratings_and_caller_rollback(self):
        self.assertEqual(self.rate(3), (2.5, 1, 1))
        self.assertEqual(self.rate(2), (2.36, 2, 3))
        self.db.rollback()
        self.assertEqual(self.rate(1), (2.18, 0, 1))

    def test_missing_and_hidden_cards(self):
        self.assertFalse(update_easy_factor(self.db, 2, "planet", 1))
        self.assertFalse(update_easy_factor(self.db, 1, "moon", 4))
        self.assertFalse(self.db.in_transaction)

    def test_early_practice_preserves_due_date_until_an_error(self):
        self.rate(4)
        self.rate(4)
        due = self.db.execute("SELECT next_due_at FROM cards WHERE user_id=1").fetchone()[0]
        for _ in range(10):
            update_easy_factor(self.db, 1, "planet", 4, practice=True)
        ef, count, actual = self.db.execute(
            "SELECT easy_factor, repetitions, next_due_at FROM cards WHERE user_id=1").fetchone()
        self.assertAlmostEqual(ef, 3.7)
        self.assertEqual((count, actual), (2, due))
        update_easy_factor(self.db, 1, "planet", 1, practice=True)
        self.assertEqual(self.db.execute(
            "SELECT repetitions, interval FROM cards WHERE user_id=1").fetchone(), (0, 1))

    def test_long_streak_cannot_overflow_next_due_date(self):
        for _ in range(60):
            self.rate(4)

    def test_dictionary_creates_then_grades_once(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "cards.sqlite"
            with closing(sqlite3.connect(path)) as db:
                self.db.backup(db)

            def add(word, user_id):
                with closing(sqlite3.connect(path)) as conn, conn:
                    conn.execute("INSERT INTO cards VALUES(?,?,0,2.5,0,0,NULL,NULL)", (user_id, word))

            words = Mock(add_word=Mock(side_effect=add))
            deps = {"db_Vocabulary": Mock(get_conn=lambda: sqlite3.connect(path)),
                    "word_review": word_review, "words": words}
            with patch.dict("sys.modules", deps):
                module = runpy.run_path(str(Path(word_review.__file__).with_name("repetition.py")))
            rate = module["update_word"]
            rate("moon", 1, 1)
            rate("moon", 4, 1)
            rate("planet", 1, 2)
            words.add_word.assert_called_once_with("moon", 1)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("SELECT round(easy_factor, 2) FROM cards WHERE word='moon'").fetchone(), (2.28,))
                self.assertEqual(db.execute("SELECT easy_factor FROM cards WHERE user_id=2").fetchone(), (1e9,))
