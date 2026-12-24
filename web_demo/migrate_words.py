"""One-time offline import. Stop dictionary writes and take a site backup first."""
from collections import Counter
from contextlib import closing
from pathlib import Path
import re
import sqlite3
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from parts.word_store import initialize


FIELDS = {
    "cards": ("user_id", "word", "meaning", "translation", "frequency_rank", "easy_factor",
              "repetitions", "interval", "reviewed_at", "next_due_at"),
    "relatives": ("user_id", "word", "frequency_rank"),
}


def connect(path, mode):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected an existing SQLite file")
    return sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=" + mode,
                           uri=True, isolation_level=None, timeout=10)


def check(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("SQLite integrity check failed")
    if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise ValueError("SQLite foreign key check failed")


def projection(db, table, *, target=False):
    names = {r[1] for r in db.execute(f"PRAGMA table_xinfo({table})")}
    expected = {"id", *FIELDS[table]}
    if target and table == "relatives":
        expected.update(("meaning", "translation"))
    if names != expected:
        raise ValueError("Unexpected dictionary schema")
    return db.execute(f"SELECT {', '.join(FIELDS[table])} FROM {table} ORDER BY id")


def migrate(site: Path, folder: Path):
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Expected a dictionary directory")
    sources = sorted(folder.glob("account-*.sqlite3"))
    if not sources:
        raise ValueError("No account files found")
    expected = {table: Counter() for table in FIELDS}
    with closing(connect(site, "rw")) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN IMMEDIATE")
        try:
            check(db)
            initialize(db)
            if not db.in_transaction:
                raise RuntimeError("Schema initialization must preserve the transaction")
            for table in FIELDS:
                if db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
                    raise ValueError("Target dictionary already contains data")

            for path in sources:
                match = re.fullmatch(r"account-([1-9][0-9]{0,18})\.sqlite3", path.name)
                if not match or path.samefile(site):
                    raise ValueError("Unexpected account file")
                uid = int(match[1])
                if uid >= 2**63 or not db.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
                    raise ValueError("Unknown dictionary owner")
                with closing(connect(path, "ro")) as src:
                    src.execute("PRAGMA query_only=ON")
                    src.execute("PRAGMA trusted_schema=OFF")
                    src.execute("BEGIN")
                    check(src)
                    for table, fields in FIELDS.items():
                        rows = projection(src, table).fetchall()
                        if any(row[0] != uid for row in rows):
                            raise ValueError("Wrong dictionary owner")
                        expected[table].update(rows)
                        marks = ", ".join("?" for _ in fields)
                        db.executemany(f"INSERT INTO {table} ({', '.join(fields)}) VALUES ({marks})", rows)

            for table, values in expected.items():
                if Counter(projection(db, table, target=True)) != values:
                    raise ValueError("Imported data differs from source")
            check(db)
            db.commit()
        except BaseException:
            db.rollback()
            raise
    return {"accounts": len(sources), **{key: sum(c.values()) for key, c in expected.items()}}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python3 -B migrate_words.py site.sqlite3 folder")
    try:
        counts = migrate(Path(sys.argv[1]), Path(sys.argv[2]))
    except (OSError, sqlite3.Error, ValueError, RuntimeError) as error:
        # Never log words, owner IDs, paths, or database rows.
        raise SystemExit("Migration failed: " + type(error).__name__) from None
    print(" ".join(f"{key}={value}" for key, value in counts.items()))
