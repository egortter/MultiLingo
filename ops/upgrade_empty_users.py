"""Upgrade the empty pilot schema only. Run after a verified SQLite backup."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3

TABLES = {"users", "sessions", "interests", "goals", "attempts", "observations", "web_profiles"}


def upgrade(path):
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("Existing absolute SQLite file expected")
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=5)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA trusted_schema = OFF")
        with db:
            db.execute("BEGIN IMMEDIATE")
            names = {r[0] for r in db.execute(
                "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            if names != TABLES:
                raise RuntimeError("Unknown schema")
            cols = {r[1] for r in db.execute("PRAGMA table_info(users)")}
            if {"login", "login_hash", "password_hash"} <= cols and "email" not in cols:
                return False
            if cols != {"id", "email", "password_hash", "display_name", "native_language",
                        "english_level", "learning_goal", "study_frequency", "created_at", "updated_at"}:
                raise RuntimeError("Unknown users table")
            if any(db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone() for table in TABLES):
                raise RuntimeError("Only an empty pilot database can be upgraded")
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("SQLite integrity check failed")
            # Preserve the existing unique index. All login hashes are lowercase hex.
            db.execute("ALTER TABLE users RENAME COLUMN email TO login_hash")
            db.execute("ALTER TABLE users ADD COLUMN login TEXT NOT NULL")
            if db.execute("PRAGMA foreign_key_check").fetchone():
                raise RuntimeError("Invalid references")
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("Invalid database after upgrade")
        return True


if __name__ == "__main__":
    print("Schema upgraded" if upgrade(Path(os.environ["ENGLISH_APP_DB_PATH"])) else "Schema already current")
