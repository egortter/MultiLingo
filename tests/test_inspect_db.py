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
                "users", "sessions", "interests", "attempts", "observations", "goals"
            })
            self.assertEqual(db.execute("SELECT COUNT(*) FROM goals").fetchone()[0], 2)

    def test_sample_is_temporary(self):
        query = ("SELECT u.display_name, COUNT(a.id) FROM users u LEFT JOIN attempts a "
                 "ON a.user_id = u.id GROUP BY u.id ORDER BY u.id")
        initial = run_console(None, ".live", query, "DELETE FROM attempts", query)
        self.assertIn("Alex | 2\nSam | 1\nKim | 0", initial)
        self.assertIn("Alex | 0\nSam | 0\nKim | 0", initial)
        self.assertIn("Alex | 2", run_console(None, query))

    def test_owner_reads_stored_values_and_real_nulls(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "owner.db"
            with closing(sqlite3.connect(path)) as db:
                db.executescript("""
                    CREATE TABLE sessions (token_hash TEXT NOT NULL, revoked_at TEXT);
                    INSERT INTO sessions VALUES ('sample-token-hash', NULL);
                    CREATE TABLE users (login TEXT, email TEXT);
                    INSERT INTO users VALUES ('sample-login', 'sample@example.test');
                """)
            result = run_console(path, "SELECT token_hash, revoked_at FROM sessions",
                                 "SELECT COUNT(*), COUNT(token_hash) FROM sessions",
                                 "SELECT login, email FROM users")
            self.assertIn("sample-token-hash | NULL", result)
            self.assertIn("COUNT(*) | COUNT(token_hash)\n1 | 1", result)
            self.assertIn("sample-login | sample@example.test", result)

    def test_owner_menu_reads_sqlite_schema(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "owner.db"
            with closing(sqlite3.connect(path)) as db:
                db.executescript(inspect_db.SAMPLE_SQL)
                db.executescript("""
                    CREATE TABLE IF NOT EXISTS cards (word TEXT);
                    CREATE TABLE IF NOT EXISTS relatives (word TEXT);
                    CREATE TABLE daily_stats (day TEXT);
                    CREATE TABLE user_streaks (current_streak INTEGER);
                    CREATE TABLE "extra ""table" (marker TEXT);
                    INSERT INTO "extra ""table" VALUES ('extra-row');
                """)
            before = path.read_bytes()
            result = run_console(path, ".tables", "9", "10", "11", 'extra "table', "daily_stats")
            self.assertRegex(result, r"(?m)^\s*9\s+daily_stats\s+Занятия по дням\s+0$")
            self.assertRegex(result, r"(?m)^\s*10\s+user_streaks\s+Серии занятий\s+0$")
            self.assertIn("current_streak\n", result)
            self.assertEqual(result.count("day\n"), 2)
            self.assertEqual(result.count("extra-row"), 2)
            self.assertNotIn("sqlite_sequence", result)
            self.assertNotIn("Ошибка SQL", result)
            self.assertEqual(before, path.read_bytes())

    def test_tables_refreshes_after_create(self):
        result = run_console(None, "CREATE TABLE new_lesson (lesson_code TEXT)",
                             "INSERT INTO new_lesson VALUES ('example-row')",
                             ".tables", "new_lesson")
        self.assertIn("new_lesson", result)
        self.assertIn("lesson_code\nexample-row", result)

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
