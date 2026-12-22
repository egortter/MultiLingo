import json
import sqlite3
import unittest
from unittest.mock import patch

import projection


class ProjectionTest(unittest.TestCase):
    def setUp(self):
        db = self.db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE users(id INTEGER PRIMARY KEY, learning_goal TEXT, email, password_hash, display_name);
            CREATE TABLE web_profiles(user_id INTEGER, occupation TEXT, hobbies);
            CREATE TABLE interests(id INTEGER, user_id INTEGER, name TEXT COLLATE NOCASE);
            CREATE TABLE attempts(id INTEGER, user_id INTEGER, activity_type TEXT, score REAL, max_score REAL);
            CREATE TABLE observations(id INTEGER, user_id INTEGER, attempt_id INTEGER, item_key TEXT,
                                      item_type TEXT, is_correct INTEGER, display);
            CREATE TABLE goals(id INTEGER, user_id INTEGER, item_key TEXT, item_type TEXT,
                               attempts_count INTEGER, correct_count INTEGER, wrong_count INTEGER, status TEXT);
            CREATE TABLE sessions(user_id INTEGER, token_hash TEXT);
            INSERT INTO users VALUES (1,'travel','SECRET','SECRET','SECRET'),(2,'SECRET',NULL,NULL,NULL);
            INSERT INTO web_profiles VALUES (1,'school','SECRET'), (2,'SECRET','SECRET');
            INSERT INTO sessions VALUES (1,'SECRET');
            INSERT INTO interests VALUES (1,1,'music'),(2,2,'SECRET'),(3,2,'SPORT');
            INSERT INTO attempts VALUES (1,1,'lesson:1',1,1),(2,2,'lesson:1SECRET',0,1),
                (3,1,'lesson:2','SECRET',1),(4,1,'lesson:1'||char(0)||'SECRET',1,1);
            INSERT INTO observations VALUES (1,1,1,'lesson:1','topic',1,'SECRET'),
                (2,1,1,'SECRET','word',1,'SECRET'),(3,2,1,'lesson:1','topic',1,'SECRET');
            INSERT INTO goals VALUES (1,1,'lesson:1','topic',1,1,0,'learning'),
                (2,1,'SECRET','topic',1,1,0,'learning'),(3,2,'lesson:3','topic',1,1,0,'SECRET');
        """)

    def test_allowed_fields(self):
        self.db.execute("PRAGMA query_only=ON")
        result = projection.export(self.db)
        self.assertNotIn("SECRET", json.dumps(result, allow_nan=False))
        self.assertFalse(self.db.in_transaction)
        self.assertEqual({name: data["rows"] for name, data in result.items()}, {
            "users": [[1, "travel"], [2, None]], "web_profiles": [[1, "school"], [2, None]],
            "interests": [[1, 1, "music"]], "attempts": [[1, 1, "lesson:1", 1, 1]],
            "observations": [[1, 1, 1, "lesson:1", 1]],
            "goals": [[1, 1, "lesson:1", 1, 1, 0, "learning"]], "sessions": [],
        })

    def test_rejects_malformed_numbers(self):
        self.db.execute("UPDATE goals SET correct_count='SECRET' WHERE id=1")
        with self.assertRaises(ValueError):
            projection.export(self.db)
        self.assertTrue(self.db.in_transaction)
        self.db.rollback()
        self.assertEqual(projection.export(self.db)["goals"]["rows"][0][4], 1)

    def test_limit_no_partial_answer(self):
        with patch.object(projection, "MAX_ROWS", 7), self.assertRaises(ValueError):
            projection.export(self.db)
        self.assertFalse(self.db.in_transaction)
        with patch.object(projection, "MAX_ROWS", 8):
            self.assertEqual(len(projection.export(self.db)), 7)


if __name__ == "__main__":
    unittest.main()
