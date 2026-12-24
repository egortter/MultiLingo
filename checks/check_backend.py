"""Run against a checkout of the backend branch. Never pass a real database."""
import argparse
from contextlib import closing
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile

from fastapi.testclient import TestClient


def request(client, method, path, status=200, token=None, data=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    response = client.request(method, "/api/v1/" + path, headers=headers, json=data)
    if response.status_code != status:
        raise AssertionError(f"{method} {path}: {response.status_code}, expected {status}")
    return response.json()


def check(app, db):
    credentials = [
        {"email": f"student{i}@example.invalid", "password": secrets.token_urlsafe(24)}
        for i in (1, 2)
    ]
    with TestClient(app) as client:
        request(client, "GET", "health")
        request(client, "GET", "profile", 401)
        print("OK: startup and anonymous access check", flush=True)
        a, b = [request(client, "POST", "auth/register", 201, data=c)["access_token"]
                for c in credentials]
        request(client, "POST", "auth/register", 409, data=credentials[0])
        request(client, "POST", "auth/login", 401,
                data={**credentials[0], "password": secrets.token_urlsafe(24)})
        for token, goal in [(a, "travel"), (b, "study")]:
            request(client, "PATCH", "profile", token=token, data={"learning_goal": goal})
        request(client, "PUT", "profile/interests", token=a, data={"items": [{"name": "music"}]})
        assert request(client, "GET", "profile/interests", token=b) == []
        assert request(client, "GET", "profile", token=b)["learning_goal"] == "study"
        assert request(client, "GET", "profile", token=a)["learning_goal"] == "travel"
        print("OK: two registrations, duplicate, wrong password, profiles and interests")

        for correct in (False, True, True):
            attempt = request(client, "POST", "attempts", 201, a, {
                "activity_type": "lesson", "score": int(correct), "max_score": 1,
                "observations": [{"item_type": "word", "key": "ticket",
                                  "display": "ticket", "is_correct": correct}],
            })
        assert request(client, "GET", "dashboard", token=a)["total_attempts"] == 3
        assert request(client, "GET", "dashboard", token=b)["total_attempts"] == 0
        request(client, "GET", f"attempts/{attempt['id']}", 404, b)
        goal, = request(client, "GET", "goals", token=a)
        assert (goal["attempts_count"], goal["correct_count"], goal["wrong_count"]) == (3, 2, 1)
        assert request(client, "GET", "goals", token=b) == []
        request(client, "PATCH", f"goals/{goal['id']}", 404, b, {"priority": 5})
        print("OK: attempts 3/0, goals 1/0, ownership checks")

        second = request(client, "POST", "auth/login", data=credentials[0])["access_token"]
        request(client, "POST", "auth/logout", token=a)
        request(client, "GET", "auth/me", 401, a)
        request(client, "GET", "auth/me", token=second)
        print("OK: logout revokes only the current session")

    # Repeat the application lifespan, then open a separate SQLite backup.
    with TestClient(app) as client:
        assert request(client, "GET", "dashboard", token=second)["total_attempts"] == 3
        assert request(client, "GET", "profile", token=b)["learning_goal"] == "study"
    backup = db.with_name("backup.sqlite3")
    with closing(sqlite3.connect(db)) as source, closing(sqlite3.connect(backup)) as copy:
        source.backup(copy)
    with closing(sqlite3.connect(backup.as_uri() + "?mode=ro", uri=True)) as copy:
        assert copy.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not copy.execute("PRAGMA foreign_key_check").fetchall()
        assert copy.execute("SELECT COUNT(*) FROM users").fetchone() == (2,)
        assert copy.execute("SELECT COUNT(*) FROM attempts").fetchone() == (3,)
    print("OK: repeated startup, backup, integrity and foreign keys")

    # Expire only B's session in the disposable test database.
    with closing(sqlite3.connect(db)) as conn:
        with conn:
            conn.execute("UPDATE sessions SET expires_at = '2000-01-01T00:00:00+00:00' "
                         "WHERE user_id = (SELECT id FROM users WHERE email = ?)",
                         (credentials[1]["email"],))
    with TestClient(app) as client:
        request(client, "GET", "profile", 401, b)
        request(client, "GET", "profile", token=second)
    # Restore into the temporary file, then restart the API on the restored data.
    with closing(sqlite3.connect(backup)) as source, closing(sqlite3.connect(db)) as dest:
        source.backup(dest)
    with TestClient(app) as client:
        assert request(client, "GET", "profile", token=b)["learning_goal"] == "study"
        assert request(client, "GET", "dashboard", token=second)["total_attempts"] == 3
    print("OK: session expiry and restoration of the test snapshot")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", type=Path, help="directory containing app/main.py")
    root = parser.parse_args().backend.resolve()
    if not (root / "app/main.py").is_file() or not __debug__:
        parser.error("Pass a backend checkout and run Python without -O")
    sys.path.insert(0, str(root))
    with tempfile.TemporaryDirectory() as folder:
        db = Path(folder).resolve() / "test.sqlite3"
        os.environ.update(ENGLISH_APP_DB_PATH=str(db), MULTILINGO_DB_PATH=str(db),
                          JWT_SECRET_KEY=secrets.token_urlsafe(48), PYTHON_DOTENV_DISABLED="1")
        from app.db import DB_PATH
        if Path(DB_PATH).resolve() != db:
            raise RuntimeError("The backend did not select the temporary database")
        from app.main import app
        try:
            check(app, db)
        finally:
            if db.is_file():
                with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
                    tables = {r[0] for r in conn.execute(
                        "SELECT name FROM sqlite_schema WHERE type='table'")}
                    for name in ("users", "sessions", "interests", "attempts", "observations", "goals"):
                        if name in tables:
                            count = conn.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
                            print(f"{name}: {count}", flush=True)


if __name__ == "__main__":
    main()
