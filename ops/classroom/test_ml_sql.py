"""Offline checks for ml_sql.py. Run with python -B -m unittest test_ml_sql."""
from contextlib import redirect_stdout
import io
import json
import secrets
import sqlite3
import unittest
from unittest.mock import patch

import ml_sql as client


class SQLTest(unittest.TestCase):
    def setUp(self):
        self.code = secrets.token_urlsafe(24)
        self.tables = {k: {"columns": v.split(), "rows": []} for k, v in client.COLUMNS.items()}
        self.tables["users"]["rows"] = [[1, "travel", "a" * 64, "b" * 104], [2, "study", None, None]]
        self.tables["sessions"]["rows"] = [[1, 3], [2, 1]]
        self.tables["cards"]["rows"] = [[1, 1, "apple", None, "яблоко", 100, 2.25, 1, 3,
                                         "2026-01-01", "2026-01-04"]]
        self.tables["relatives"]["rows"] = [[1, 1, "pear", 110]]
        self.tables["attempts"]["rows"] = [[1, 1, "lesson:1", 1, 1]]
        network = patch.object(client.http.client, "HTTPSConnection")
        self.addCleanup(network.stop)
        self.conn = network.start().return_value
        self.response = self.conn.getresponse.return_value.__enter__.return_value
        self.response.status = 200
        self.response.read.return_value = json.dumps({"tables": self.tables}).encode()

    def sql(self, line):
        with redirect_stdout(io.StringIO()) as out:
            client.run(self.code, line)
        return out.getvalue()

    def test_sessions(self):
        self.assertIn("всего сеансов 4", self.sql(".tables"))
        self.assertIn("1 | 3", self.sql("sessions"))
        self.assertIn("4", self.sql("SELECT SUM(session_count) FROM sessions"))
        with self.assertRaises(sqlite3.DatabaseError):
            self.sql("SELECT token_hash FROM sessions")

    def test_hash_values(self):
        rendered = self.sql("SELECT login_hash, password_hash FROM users")
        self.assertIn("a" * 64 + " | " + "b" * 104, rendered)
        self.assertIn("NULL | NULL", rendered)
        self.assertEqual(self.conn.request.call_args.kwargs["headers"]["X-MultiLingo-SQL"], "3")

    def test_vocabulary(self):
        self.assertIn("cards", self.sql(".tables"))
        self.assertIn("next_due_at", self.sql(".schema cards"))
        self.assertIn("frequency_rank", self.sql(".schema relatives"))
        self.assertIn("1 | apple | яблоко | 2.25 | 2026-01-04 | pear | 110",
                      self.sql("SELECT u.id, c.word, c.translation, c.easy_factor, c.next_due_at, "
                               "r.word, r.frequency_rank FROM users u JOIN cards c ON c.user_id=u.id "
                               "JOIN relatives r ON r.user_id=u.id"))
        self.assertIn("real | integer | text",
                      self.sql("SELECT typeof(easy_factor), typeof(interval), typeof(reviewed_at) FROM cards"))

    def test_select_and_refresh(self):
        self.assertIn("1 | travel", self.sql("users"))
        self.assertIn("2 | 0", self.sql("SELECT u.id, COUNT(a.id) FROM users u "
                                       "LEFT JOIN attempts a ON a.user_id=u.id GROUP BY u.id"))
        self.assertIn("1 | 1", self.sql("SELECT user_id, COUNT(*) FROM attempts GROUP BY user_id"))
        self.assertIn("COUNT(*)\n2", self.sql("SELECT COUNT(*) FROM users"))
        self.assertIn("learning_goal", self.sql(".schema users"))
        self.assertEqual(self.conn.request.call_count, 5)
        for args, kwargs in self.conn.request.call_args_list:
            self.assertEqual(args, ("POST", client.PATH))
            self.assertEqual(set(kwargs), {"headers"})
            self.assertTrue(kwargs["headers"]["Authorization"] == "Bearer " + self.code)
        self.response.status = 401
        with self.assertRaises(client.ServiceError):
            self.sql("users")

    def test_legacy_section_is_not_a_table(self):
        old = {"columns": ["user_id", "occupation"], "rows": []}
        self.tables["web_profiles"] = old
        self.response.read.return_value = json.dumps({"tables": self.tables}).encode()
        self.assertNotIn("web_profiles", self.sql(".tables"))
        self.assertNotIn("web_profiles", self.sql(".schema"))
        self.assertIn("1 | travel", self.sql("users"))
        with self.assertRaises(sqlite3.DatabaseError):
            self.sql("SELECT * FROM web_profiles")
        old["rows"] = [[1, "SECRET"]]
        self.response.read.return_value = json.dumps({"tables": self.tables}).encode()
        with self.assertRaises(client.ServiceError):
            self.sql(".tables")

    def test_read_only(self):
        for line in ("ATTACH ':memory:' AS copy", "PRAGMA query_only=0", "BEGIN", "DELETE FROM users",
                     "DELETE FROM relatives", "UPDATE cards SET interval=3", "DROP TABLE users",
                     "SELECT load_extension('file')", "SELECT * FROM sqlite_master"):
            with self.subTest(line=line), self.assertRaises(sqlite3.Error):
                self.sql(line)

    def test_failure_does_not_redirect_or_reuse(self):
        for n, status in enumerate((302, 401, 429, 503), 1):
            self.response.status = status
            with self.assertRaises(client.ServiceError) as err:
                self.sql(".tables")
            self.assertNotIn(self.code, str(err.exception))
            self.assertEqual(self.conn.request.call_count, n)
        self.response.status = 200
        for data in (b"{}", b"X" * (client.MAX_BYTES + 1)):
            self.response.read.return_value = data
            with self.assertRaises(client.ServiceError):
                self.sql("users")

    @patch.object(client.sys.stdin, "isatty", return_value=False)
    def test_no_plain_input(self, _):
        with self.assertRaises(client.ServiceError):
            client.main()
        self.conn.request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
