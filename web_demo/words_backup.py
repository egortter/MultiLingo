"""One private snapshot for all persistent student dictionaries, run as the words service."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory

SOURCE = Path("/var/lib/multilingo-words")
BACKUPS = Path("/var/lib/multilingo-words-backups")
ACCOUNT = re.compile(r"account-([1-9][0-9]{0,18})\.sqlite3")
RUN = re.compile(r"words-[0-9]{8}T[0-9]{12}Z")
MARKER = ".multilingo-verified-v1.json"


def digest(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Unexpected dictionary file")
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            result.update(chunk)
    return result.hexdigest()


def copy_one(source, target, uid):
    if source.is_symlink() or not source.is_file() or uid >= 2**63:
        raise ValueError("Unexpected dictionary source")
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as live, \
            closing(sqlite3.connect(target)) as saved:
        live.execute("PRAGMA trusted_schema=OFF")
        saved.execute("PRAGMA trusted_schema=OFF")
        live.backup(saved, pages=256)
        if saved.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
            raise RuntimeError("Backup is not self-contained")
    target.chmod(0o600)
    with closing(sqlite3.connect(target.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Dictionary integrity check failed")
        tables = {name for name, in db.execute(
            "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if tables != {"cards", "relatives"}:
            raise ValueError("Unexpected dictionary schema")
        for table in ("cards", "relatives"):
            if db.execute(f"SELECT 1 FROM {table} WHERE typeof(user_id) <> 'integer' "
                          "OR user_id IS NOT ? LIMIT 1", (uid,)).fetchone():
                raise ValueError("Dictionary owner mismatch")


def verified(folder):
    # Never rotate an unmarked, incomplete or modified directory, even with a matching name.
    if not RUN.fullmatch(folder.name) or folder.is_symlink() or not folder.is_dir():
        return False
    marker = folder / MARKER
    if marker.is_symlink() or not marker.is_file():
        return False
    try:
        files = [p for p in folder.iterdir() if p != marker]
        if not files or any(not ACCOUNT.fullmatch(p.name) for p in files):
            return False
        return json.loads(marker.read_text("ascii")) == {
            "run": folder.name, "files": {p.name: digest(p) for p in files}}
    except (OSError, ValueError):
        return False


def snapshot(source=SOURCE, backups=BACKUPS):
    if source.is_symlink() or not source.is_dir() or backups.is_symlink() or not backups.is_dir():
        raise ValueError("Expected service state directories")
    if source.samefile(backups):
        raise ValueError("Use separate directories")
    files = sorted(p for p in source.iterdir() if ACCOUNT.fullmatch(p.name))
    if not files:
        return None
    with TemporaryDirectory(dir=backups) as temp:
        stage = Path(temp) / "snapshot"
        stage.mkdir(mode=0o700)
        hashes = {}
        for path in files:
            target = Path(temp) / path.name
            copy_one(path, target, int(ACCOUNT.fullmatch(path.name)[1]))
            target.rename(stage / path.name)
            hashes[path.name] = digest(stage / path.name)
        name = datetime.now(timezone.utc).strftime("words-%Y%m%dT%H%M%S%fZ")
        marker = stage / MARKER
        marker.write_text(json.dumps({"run": name, "files": hashes}), encoding="ascii")
        marker.chmod(0o600)
        result = backups / name
        if os.path.lexists(result):
            raise FileExistsError("Snapshot already exists")
        stage.rename(result)
    runs = sorted(p for p in backups.iterdir() if verified(p))
    if result not in runs:
        raise RuntimeError("Published snapshot verification failed")
    for old in runs[:-7]:
        # Only unlink files named by the rechecked manifest, never recurse into other paths.
        if old != result and verified(old):
            names = json.loads((old / MARKER).read_text("ascii"))["files"]
            for filename in names:
                if not ACCOUNT.fullmatch(filename):
                    raise ValueError("Invalid snapshot entry")
                (old / filename).unlink()
            (old / MARKER).unlink()
            old.rmdir()
    return result


if __name__ == "__main__":
    os.umask(0o077)
    result = snapshot(SOURCE.resolve(strict=True), BACKUPS.resolve(strict=True))
    if result:
        print("Verified dictionary snapshot", result.name)
    else:
        print("No dictionaries yet")
