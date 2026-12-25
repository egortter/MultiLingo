"""Проверка с копией API аккаунтов и временной SQLite. Запускать отдельным процессом."""
import json
import os
from pathlib import Path
from secrets import token_urlsafe
import sys
import tempfile

from fastapi import FastAPI
from fastapi.testclient import TestClient


def main(site, backend, folder):
    db_path = str(folder / "check.sqlite3")
    os.environ.update(MULTILINGO_LOCAL_ONLY="1", MULTILINGO_ACCOUNT_MODE="1",
                      MULTILINGO_BACKEND_DIR=str(backend), MULTILINGO_DB_PATH=db_path,
                      ENGLISH_APP_DB_PATH=db_path, MULTILINGO_LOGIN_KEY=token_urlsafe(36),
                      JWT_SECRET_KEY=token_urlsafe(36), PYTHON_DOTENV_DISABLED="1")
    sys.path.insert(0, str(site))
    import accounts
    from parts import personal_lessons, lesson_tasks
    app = FastAPI()
    _, data = accounts.configured_accounts(app, None, None)
    sample = json.loads((site / "parts/sample_lesson.json").read_text())
    lesson = lesson_tasks.normalize(sample)
    auth = "/api/auth/"
    route = "/api/my-lessons"
    history = route + "/history"
    user = {"login": "test1", "password": token_urlsafe(24)}
    with TestClient(app, base_url="https://testserver") as client:
        assert client.get(history).status_code == 401
        assert client.post(auth + "register", json=user).status_code == 201
        with data.backend.get_connection() as db:
            assert db.execute("PRAGMA database_list").fetchone()[2] == db_path
            uid, = db.execute("SELECT id FROM users").fetchone()
            lid = db.execute("""INSERT INTO personal_lessons(user_id,source,status)
                                VALUES (?,'generated','building')""", (uid,)).lastrowid
            personal_lessons.save_lesson(db, lid, uid, lesson)
        assert not client.get(history).json()["lessons"]
        task = lesson["exercises"][0]
        solution = task["solution"]
        path = f"{route}/{lid}"
        for answer in ["b" if solution == "a" else "a", solution]:
            reply = client.post(path + "/attempts", json={"exercise_id": 1, "duration_seconds": 18,
                                                         "answer": answer})
            assert reply.status_code == 200 and reply.json()["correct"] == (answer == solution)
        assert client.post(auth + "logout").status_code == 204
        assert client.post(auth + "register", json=dict(user, login="test2")).status_code == 201
        assert client.get(path).status_code == 404
        assert not client.get(history + f"?user_id={uid}").json()["lessons"]
        assert client.post(auth + "logout").status_code == 204
        assert client.post(auth + "login", json=user).status_code == 200
        result = client.get(history)
        assert "no-store" in result.headers["cache-control"]
        item, = result.json()["lessons"]
        assert (item["id"], item["solved"], item["correct"], item["attempts"],
                item["duration_seconds"]) == (lid, 1, 1, 2, 36)
        assert item["exercises"][0]["corrected"]
        assert client.get(path).json()["exercises"][0]["solved"]
        with data.backend.get_connection() as db:
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
            assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        print("OK: two accounts, saved lesson, corrected answer, re-login, isolation, SQLite integrity")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(temp).resolve())
