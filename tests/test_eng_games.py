"""Из корня проекта запустить python3 -B tests/test_eng_games.py."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT), *sys.path]):
    from eng_games import db, start


class GamesTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(folder.name)

    def test_module_uses_its_own_db_and_explicit_student(self):
        # При «from db import ...» первым нашёлся бы этот посторонний модуль.
        Path("db.py").write_text('raise ImportError("wrong db")\n', encoding="utf-8")

        def launch(*args):
            return subprocess.run([sys.executable, "-B", "-m", "eng_games", *args],
                                  env=dict(os.environ, PYTHONPATH=str(ROOT)),
                                  capture_output=True, text=True, timeout=10)

        self.assertNotEqual(launch().returncode, 0)
        self.assertNotEqual(launch("0").returncode, 0)
        self.assertFalse(Path("cards.db").exists())
        for student in ("42", "7", "42"):
            result = launch(student)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("apple", result.stdout)
        with closing(sqlite3.connect("cards.db")) as conn:
            rows = conn.execute("SELECT user_id, COUNT(*) FROM cards GROUP BY user_id").fetchall()
            self.assertCountEqual(rows, [(42, 5), (7, 5)])

    def test_round_does_not_borrow_another_students_word(self):
        db.init_db()
        for word in ("apple", "tree", "sun", "milk"):
            db.add_word(word, "подсказка", 42)
        db.add_word("moon", "луна", 7)
        self.assertEqual(start.get_user_cards(7), [("moon", "луна", 2.5)])
        self.assertIsNone(start.get_five_words(42))
        db.add_word("cat", "кот", 42)
        words = start.get_five_words(42)
        self.assertCountEqual([row["word"] for row in words], ["apple", "tree", "sun", "milk", "cat"])

    def test_repeated_letters_and_bounds(self):
        word, = start.prepare_round([("apple", "яблоко", 2.5)], count=1, extra_count=0)
        self.assertCountEqual(word["bank"], "apple")
        for step, letter in enumerate("APPLE"):
            self.assertTrue(start.is_correct_letter(word, step, letter))
        for step, letter in ((-1, "e"), (1, "a"), (5, "e")):
            self.assertFalse(start.is_correct_letter(word, step, letter))


if __name__ == "__main__":
    unittest.main()
