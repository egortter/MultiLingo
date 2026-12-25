"""Перевод в ранее сохранённом уроке. Временная SQLite и копия API сайта. Запускать отдельным процессом."""
import json
from unittest.mock import patch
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
        task = lesson["exercises"][7]
        path = f"{route}/{lid}"
        exercise = client.get(path).json()["exercises"][7]
        assert exercise["translation"] and "solution" not in exercise
        payload = {"exercise_id": task["exercise_id"], "duration_seconds": 18,
                   "answer": "In the evenings, I play video games."}

        def verify(expected):
            with data.backend.get_connection() as db:
                for table in ("attempts", "lesson_attempts", "observations"):
                    assert db.execute(f"SELECT COUNT(*) FROM {table} WHERE user_id=?", (uid,)).fetchone()[0] == expected
        from parts import lesson_generation
        with patch.object(lesson_generation, "gateway") as model:
            assert client.post(path + "/attempts", json=payload).status_code == 409
            model.assert_not_called()
            payload["ai_check"] = True
            for failure in ("not json", '{"verdict":"unsure","hint":""}'):
                model.return_value = failure
                assert client.post(path + "/attempts", json=payload).status_code == 503
                verify(0)
            model.side_effect = lesson_generation.Unavailable("429")
            assert client.post(path + "/attempts", json=payload).status_code == 503
            verify(0)
            model.side_effect = lesson_generation.Unavailable("502")
            model.reset_mock()
            assert client.post(path + "/attempts", json=payload).status_code == 503
            assert model.call_count == 2
            verify(0)
            model.side_effect = None
            model.return_value = '{"verdict":"meaning_error","hint":"Check the time of day."}'
            wrong = dict(payload, answer="I play video games in the morning.")
            rejected = client.post(path + "/attempts", json=wrong)
            assert not rejected.json()["correct"] and "time of day" in rejected.json()["feedback"]
            verify(1)
            model.return_value = '{"verdict":"accept","hint":""}'
            accepted = client.post(path + "/attempts", json=payload)
            assert accepted.json()["correct"]
            verify(2)
            sent = json.loads(model.call_args.args[0].splitlines()[-1])
            assert sent == {"source": task["passage"], "example": task["solution"], "answer": payload["answer"]}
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
        assert item["exercises"][7]["corrected"]
        assert client.get(path).json()["exercises"][7]["solved"]
        with data.backend.get_connection() as db:
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
            assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        print("OK: two accounts, saved lesson, corrected answer, re-login, isolation, SQLite integrity")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(temp).resolve())
