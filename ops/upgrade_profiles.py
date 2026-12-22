"""Create a new six-table SQLite file. Stop writers and keep the original for rollback."""
from contextlib import closing
import hmac
from itertools import zip_longest
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

TABLES = {"users", "sessions", "interests", "goals", "attempts", "observations"}


def validate(db, expected):
    names = {row[0] for row in db.execute(
        "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    if names != expected:
        raise RuntimeError("Unexpected account schema")
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise RuntimeError("Invalid SQLite file")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise RuntimeError("Broken foreign keys")


def compare(before, after):
    for table in sorted(TABLES | {"sqlite_sequence"}):
        columns = [row[1] for row in before.execute(f"PRAGMA table_info({table})")
                   if not (table == "users" and row[1] == "login")]
        if columns != [row[1] for row in after.execute(f"PRAGMA table_info({table})")]:
            raise RuntimeError("Unexpected column changes")
        projection = ", ".join('"' + name.replace('"', '""') + '"' for name in columns)
        order = "name" if table == "sqlite_sequence" else "id"
        query = f"SELECT {projection} FROM {table} ORDER BY {order}"
        for left, right in zip_longest(before.execute(query), after.execute(query)):
            if left != right or tuple(map(type, left)) != tuple(map(type, right)):
                raise RuntimeError(f"Data mismatch in {table}")


def upgrade(source, target):
    key = os.environ.get("JWT_SECRET_KEY", "")
    if len(key) < 32:
        raise RuntimeError("Missing or short JWT_SECRET_KEY")
    source, target = Path(source).absolute(), Path(target).absolute()
    if source.is_symlink() or not source.is_file():
        raise ValueError("Expected an existing SQLite source")
    if any(os.path.lexists(str(target) + s) for s in ("", "-wal", "-shm", "-journal")):
        raise FileExistsError("Output or SQLite sidecar already exists")
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        path = Path(temp) / "new.sqlite3"
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as old, \
                closing(sqlite3.connect(path)) as new:
            old.execute("PRAGMA query_only=ON")
            old.execute("PRAGMA trusted_schema=OFF")
            old.execute("BEGIN")
            validate(old, TABLES | {"web_profiles"})
            for login, lookup in old.execute("SELECT login, login_hash FROM users"):
                expected = hmac.new(key.encode(), login.strip().lower().encode(), "sha256").hexdigest()
                if not hmac.compare_digest(expected, lookup):
                    raise RuntimeError("Wrong lookup key or inconsistent login hash")
            old.backup(new)
            new.execute("PRAGMA journal_mode=DELETE")
            new.execute("PRAGMA foreign_keys=ON")
            new.execute("PRAGMA trusted_schema=OFF")
            new.execute("PRAGMA secure_delete=ON")
            with new:
                new.execute("BEGIN IMMEDIATE")
                new.execute("ALTER TABLE users DROP COLUMN login")
                new.execute("DROP TABLE web_profiles")
            new.execute("VACUUM")
            validate(new, TABLES)
            compare(old, new)
        path.chmod(0o600)
        # Hard linking publishes only the checked copy, without overwriting an existing file.
        os.link(path, target)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: upgrade_profiles.py source.sqlite3 new.sqlite3")
    os.umask(0o077)
    upgrade(*sys.argv[1:])
    print("Verified six account tables, login hashes and ID counters. Original retained.")
