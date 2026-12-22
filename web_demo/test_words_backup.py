"""Run without a server or real student data."""
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import words_backup as backup


class TestWordsBackup(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name).resolve() / "data"
        self.copies = self.source.parent / "copies"
        self.source.mkdir()
        self.copies.mkdir()

    def create(self, uid):
        path = self.source / f"account-{uid}.sqlite3"
        db = sqlite3.connect(path)
        self.addCleanup(db.close)
        db.execute("PRAGMA journal_mode=WAL")
        with db:
            for table in ("cards", "relatives"):
                db.execute(f"CREATE TABLE {table}(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, word TEXT)")
                db.execute(f"INSERT INTO {table}(user_id,word) VALUES(?, 'hello')", (uid,))
        return db

    def save(self):
        return backup.snapshot(self.source, self.copies)

    def test_wal_restore_and_rotation(self):
        self.assertIsNone(self.save())
        self.create(1)
        db = self.create(2)
        (self.source / "guest-1.sqlite3").write_bytes(b"ignore")
        foreign = self.copies / "words-20000101T010000000000Z"
        foreign.mkdir()
        (foreign / "note").write_text("keep")
        runs = [self.save() for _ in range(8)]
        self.assertFalse(runs[0].exists())
        self.assertEqual(set(self.copies.iterdir()), {foreign, *runs[1:]})
        self.assertEqual((foreign / "note").read_text(), "keep")
        last = runs[-1]
        self.assertEqual(last.stat().st_mode & 0o777, 0o700)
        self.assertFalse((last / "guest-1.sqlite3").exists())
        with db:
            db.execute("DELETE FROM cards")
        for uid in (1, 2):
            path = last / f"account-{uid}.sqlite3"
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as restored:
                self.assertEqual(restored.execute("SELECT user_id, word FROM cards").fetchall(), [(uid, "hello")])
        (runs[1] / "account-2.sqlite3").write_bytes(b"changed")
        self.save()
        self.assertTrue(runs[1].exists())
        self.assertEqual(sum(map(backup.verified, self.copies.iterdir())), 7)

    def test_failed_run_keeps_old_snapshots_and_publishes_nothing(self):
        self.create(1)
        db = self.create(2)
        old = self.save()
        for table in ("cards", "relatives"):
            with db:
                db.execute(f"UPDATE {table} SET user_id=1")
            with self.assertRaisesRegex(ValueError, "owner mismatch"):
                self.save()
            with db:
                db.execute(f"UPDATE {table} SET user_id=2")
        invalid = self.source / "account-3.sqlite3"
        invalid.write_bytes(b"bad database")
        with self.assertRaises(sqlite3.DatabaseError):
            self.save()
        self.assertEqual(list(self.copies.iterdir()), [old])
        self.assertTrue(backup.verified(old))


if __name__ == "__main__":
    unittest.main()
