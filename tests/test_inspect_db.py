"""Run with python -B tests/test_inspect_db.py. Only standard Python modules."""
from contextlib import closing, redirect_stdout
from io import StringIO
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ops"))
import inspect_db


def run_console(path, *commands):
    output = StringIO()
    with patch("builtins.input", side_effect=[*commands, ".quit"]), redirect_stdout(output):
        inspect_db.main(path)
    return output.getvalue()


class TestSQL(unittest.TestCase):
    def test_examples(self):
        with closing(sqlite3.connect(":memory:")) as db:
            inspect_db.configure(db, False)
            db.executescript(inspect_db.SAMPLE_SQL)
            self.assertEqual(set(inspect_db.schema(db)), {
                "users", "sessions", "interests", "attempts", "observations", "goals", "cards", "relatives"
            })
            self.assertEqual(db.execute("SELECT COUNT(*) FROM goals").fetchone()[0], 2)

    def test_shared_dictionary(self):
        result = run_console(None, ".words", "7", "8",
                             "SELECT u.display_name, c.word FROM users u JOIN cards c ON c.user_id = u.id")
        self.assertIn("Alex | journey", result)
        self.assertIn("Kim | journey", result)
        self.assertIn("travel", result)
        self.assertIn("next_due_at", result)

    def test_sample_is_temporary(self):
        query = ("SELECT u.display_name, COUNT(a.id) FROM users u LEFT JOIN attempts a "
                 "ON a.user_id = u.id GROUP BY u.id ORDER BY u.id")
        initial = run_console(None, ".live", query, "DELETE FROM attempts", query)
        self.assertIn("Alex | 2\nSam | 1\nKim | 0", initial)
        self.assertIn("Alex | 0\nSam | 0\nKim | 0", initial)
        self.assertIn("Alex | 2", run_console(None, query))

    def test_existing_file_stays_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "school.db"
            with closing(sqlite3.connect(path)) as db:
                db.executescript(inspect_db.SAMPLE_SQL)
            before = path.read_bytes()
            result = run_console(path, "users", "PRAGMA query_only=OFF", "DELETE FROM users",
                                 ".demo", "SELECT COUNT(*) FROM users", ".live", "SELECT COUNT(*) FROM users")
            self.assertIn("key-one", result)
            self.assertIn("sample-hash-one", result)
            self.assertEqual(inspect_db.cell("x" * 115), "x" * 115)
            self.assertIn("COUNT(*)\n0", result)
            self.assertIn("COUNT(*)\n3", result)
            self.assertEqual(before, path.read_bytes())


if __name__ == "__main__":
    unittest.main()
