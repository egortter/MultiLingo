"""Online backup of the account database. Never replace the live database."""
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory

TABLES = {"users", "sessions", "interests", "goals", "attempts", "observations", "web_profiles"}


def validate(db):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    if not TABLES.issubset(tables):
        raise RuntimeError("Account schema is incomplete")
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise RuntimeError("SQLite integrity check failed")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise RuntimeError("Missing foreign key")
    return {name: db.execute(f"SELECT count(*) FROM {name}").fetchone()[0] for name in TABLES}


def snapshot(source, folder):
    name = datetime.now(timezone.utc).strftime("site-%Y%m%dT%H%M%S%fZ.sqlite3")
    with TemporaryDirectory(dir=folder) as temp:
        target = Path(temp) / "snapshot.sqlite3"
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as live, \
                closing(sqlite3.connect(target)) as backup:
            live.backup(backup, pages=256)
            backup.execute("PRAGMA journal_mode=DELETE")
            counts = validate(backup)
        # Exercise restoration on a private scratch file, never on the source.
        with closing(sqlite3.connect(target.as_uri() + "?mode=ro", uri=True)) as saved, \
                closing(sqlite3.connect(Path(temp) / "restore.sqlite3")) as restored:
            saved.backup(restored)
            if validate(restored) != counts:
                raise RuntimeError("Restored row counts differ")
        target.chmod(0o600)
        target.replace(folder / name)
    # Rotate only copies made by this job, after a new copy passed both checks.
    copies = sorted(f for f in folder.iterdir()
                    if re.fullmatch(r"site-\d{8}T\d{12}Z\.sqlite3", f.name)
                    and f.is_file() and not f.is_symlink())
    for old in copies[:-7]:
        old.unlink()
    print("Verified backup and test restore", name)


if __name__ == "__main__":
    os.umask(0o077)
    snapshot(Path(os.environ["ENGLISH_APP_DB_PATH"]), Path("/var/lib/multilingo-db-backups"))
