"""Small offline fixtures only. Run python3 -B web_demo/test_migrate_words.py."""
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "web_demo")]
from migrate_words import migrate, initialize

SCHEMA = """
CREATE TABLE cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, word TEXT NOT NULL,
    meaning TEXT, translation TEXT, frequency_rank INTEGER NOT NULL,
    easy_factor REAL DEFAULT 2.5, repetitions INTEGER DEFAULT 0, interval INTEGER DEFAULT 0,
    reviewed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, next_due_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE relatives (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
    word TEXT NOT NULL, frequency_rank INEGER NOT NULL
);
"""


class TestWordsImport(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.site = Path(temp.name) / "site.sqlite3"
        self.folder = self.site.parent / "accounts"
        self.folder.mkdir()
        with closing(sqlite3.connect(self.site)) as db:
            db.executescript("CREATE TABLE users(id INTEGER PRIMARY KEY); INSERT INTO users VALUES (1),(2);")
        self.sources = []
        for uid in (1, 2):
            path = self.folder / f"account-{uid}.sqlite3"
            self.sources.append(path)
            self.write(path, SCHEMA)
            self.write(path, f"""
                INSERT INTO cards VALUES
                  (17,{uid},'journey','a trip','путь',{uid},2.75,4,11,'2026-01-03 04:05:06','2026-01-14 04:05:06');
                INSERT INTO relatives VALUES (23,{uid},'trip',{uid});
            """)

    def write(self, path, sql):
        with closing(sqlite3.connect(path)) as db:
            db.executescript(sql)

    def read(self, sql):
        with closing(sqlite3.connect(self.site)) as db:
            return db.execute(sql).fetchall()

    def verify_abort(self):
        with self.assertRaises((ValueError, sqlite3.Error)):
            migrate(self.site, self.folder)
        self.assertEqual(self.read("SELECT id FROM users ORDER BY id"), [(1,), (2,)])
        self.assertFalse(self.read("SELECT 1 FROM sqlite_schema WHERE name IN ('cards','relatives')"))

    def test_roundtrip(self):
        self.write(self.sources[0], """
           INSERT INTO cards (user_id,word,meaning,translation,frequency_rank)
           VALUES (1,'London',NULL,NULL,0);
        """)
        before = [p.read_bytes() for p in self.sources]
        self.assertEqual(migrate(self.site, self.folder), {"accounts": 2, "cards": 3, "relatives": 2})
        for table in ("cards", "relatives"):
            rows = []
            for path in self.sources:
                with closing(sqlite3.connect(path)) as src:
                    rows.extend(row[1:] for row in src.execute("SELECT * FROM " + table))
            query = ("SELECT id, user_id, word, frequency_rank FROM relatives" if table == "relatives"
                     else "SELECT * FROM cards")
            self.assertCountEqual([row[1:] for row in self.read(query)], rows)
        self.assertEqual(self.read("SELECT meaning, translation FROM relatives"), [(None, None)] * 2)
        self.assertEqual(self.read("PRAGMA foreign_key_check"), [])
        self.assertEqual(self.read("PRAGMA integrity_check"), [("ok",)])
        with self.assertRaises(ValueError):
            migrate(self.site, self.folder)
        self.assertEqual(self.read("SELECT count(*) FROM cards"), [(3,)])
        self.assertEqual([p.read_bytes() for p in self.sources], before)

    def test_orphan(self):
        self.sources[1].rename(self.folder / "account-3.sqlite3")
        self.verify_abort()

    def test_wrong_owner(self):
        self.write(self.sources[1], "UPDATE relatives SET user_id=1")
        self.verify_abort()

    def test_duplicate(self):
        self.write(self.sources[1], """
            INSERT INTO cards(user_id,word,frequency_rank) VALUES (2,'journey',9)
        """)
        self.verify_abort()

    def test_unknown_field(self):
        self.write(self.sources[1], "ALTER TABLE cards ADD COLUMN another_field TEXT")
        self.verify_abort()

    def test_nonempty_relatives(self):
        with closing(sqlite3.connect(self.site)) as db:
            initialize(db)
            db.execute("INSERT INTO relatives(user_id,word,frequency_rank) VALUES(2,'stay',7)")
            db.commit()
        with self.assertRaises(ValueError):
            migrate(self.site, self.folder)
        self.assertEqual(self.read("SELECT word FROM relatives"), [("stay",)])
        self.assertEqual(self.read("SELECT count(*) FROM cards"), [(0,)])

    def test_projection_change(self):
        with closing(sqlite3.connect(self.site)) as db:
            initialize(db)
            db.executescript("""
                CREATE TRIGGER change_after_insert AFTER INSERT ON cards
                BEGIN UPDATE cards SET interval=333 WHERE id=NEW.id; END;
            """)
        with self.assertRaises(ValueError):
            migrate(self.site, self.folder)
        for table in ("cards", "relatives"):
            self.assertFalse(self.read("SELECT 1 FROM " + table))

    def test_missing_site(self):
        missing = self.folder / "absent.sqlite3"
        with self.assertRaises(ValueError):
            migrate(missing, self.folder)
        self.assertFalse(missing.exists())


if __name__ == "__main__":
    unittest.main()
