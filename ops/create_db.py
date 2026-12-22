"""Initialise a new permanent database once. Refuse to replace an existing file."""
import os
from pathlib import Path
import sqlite3
import sys
from contextlib import closing
from tempfile import TemporaryDirectory

from backup import validate


def main():
    os.umask(0o077)
    target = Path(os.environ["ENGLISH_APP_DB_PATH"])
    if not target.is_absolute() or target.exists() or target.is_symlink():
        raise RuntimeError("Need a new absolute SQLite path")
    if any(Path(str(target) + ext).exists() for ext in ("-wal", "-shm", "-journal")):
        raise RuntimeError("Review existing SQLite sidecar files")
    legacy = os.getenv("MULTILINGO_DB_PATH")
    if legacy and Path(legacy) != target:
        raise RuntimeError("Database paths differ")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web_demo"))
    from accounts import load_backend, initialize
    with TemporaryDirectory(dir=target.parent) as temp:
        tmp = Path(temp) / "initial.sqlite3"
        os.environ.update(ENGLISH_APP_DB_PATH=str(tmp), MULTILINGO_DB_PATH=str(tmp))
        initialize(load_backend())
        with closing(sqlite3.connect(tmp)) as db:
            if any(validate(db).values()):
                raise RuntimeError("New database is not empty")
            if db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]:
                raise RuntimeError("Could not checkpoint database")
        tmp.chmod(0o600)
        os.link(tmp, target)
    print("Database created with seven empty tables")


if __name__ == "__main__":
    main()
