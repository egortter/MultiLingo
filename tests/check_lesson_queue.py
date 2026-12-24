"""Run from the root with python -B tests/check_lesson_queue.py /path/to/backend."""
from contextlib import closing
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
from tempfile import TemporaryDirectory
import threading
import time
from unittest.mock import patch

from fastapi.testclient import TestClient


WEB = Path(__file__).resolve().parents[1] / "web_demo"
LESSONS = "/api/my-lessons"
SAMPLE = WEB / "parts/sample_lesson.json"


class Generation:
    """Управляем вызовом модели, оставляя настоящими очередь, API и SQLite."""

    def __init__(self, fail=False):
        self.started = threading.Event()
        self.release = threading.Event()
        self.fail = fail

    def run(self, get_connection, user_id):
        with get_connection() as db:
            level = db.execute("SELECT english_level FROM users WHERE id=?", (user_id,)).fetchone()[0]
        self.started.set()
        if not self.release.wait(10):
            raise TimeoutError("Test did not release lesson generation")
        if self.fail:
            raise RuntimeError("Simulated model error")
        return dict(json.loads(SAMPLE.read_text(encoding="utf-8")), level=level)


def check(client, path, generate, jobs):
    from parts.lesson_tasks import normalize

    first, second, third, failed, retry = jobs
    exercises = normalize(json.loads(SAMPLE.read_text(encoding="utf-8")))["exercises"]
    assert len(exercises) == 9

    def call(method, route, code=200, body=None):
        response = client.request(method, route, json=body)
        assert response.status_code == code, (method, route, response.status_code, code)
        if code == 200 and response.content:
            return response.json()

    def register():
        account = {"login": "test_" + secrets.token_hex(5), "password": secrets.token_urlsafe(24)}
        call("POST", "/api/auth/register", 201, account)
        return account

    def login(account):
        call("POST", "/api/auth/logout", 204)
        call("POST", "/api/auth/login", body=account)

    def state(status, upcoming=None, *, ensure=False):
        data = call("POST", LESSONS + "/ensure") if ensure else call("GET", LESSONS)
        assert data["status"] == status and data["next_status"] == upcoming, data
        assert len(data["lessons"]) == int(status == "ready"), data
        return data

    def finish(job, status="ready", upcoming=None):
        job.release.set()
        deadline = time.monotonic() + 5
        while True:
            data = call("GET", LESSONS)
            if (data["status"], data["next_status"]) == (status, upcoming):
                return state(status, upcoming)
            assert time.monotonic() < deadline, data
            time.sleep(0.02)

    def answer(url, task):
        payload = {"exercise_id": task["exercise_id"], "answer": task["solution"]}
        result = call("POST", url + "/attempts", body=payload)
        assert result["correct"] is True, (task["exercise_id"], result)

    def rows():
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            return db.execute("SELECT id, status FROM personal_lessons ORDER BY id").fetchall()

    student = register()
    state("empty")
    state("empty", ensure=True)
    assert rows() == [] and generate.call_count == 0
    call("PUT", "/api/me", body={"goal": "travel", "english_level": "B1", "interests": ["games"]})
    assert first.started.wait(5), "Saving the profile did not start a lesson"
    login(student)
    assert state("generating", ensure=True)["profile_level"] == "B1"
    assert generate.call_count == len(rows()) == 1
    lesson = finish(first)["lessons"][0]
    assert lesson["level"] == "B1" and lesson["solved"] == 0 and lesson["total"] == len(exercises)
    current = f"{LESSONS}/{lesson['id']}"
    call("POST", current + "/start")
    assert second.started.wait(5), "Opening the first lesson did not schedule the next"
    call("POST", current + "/start")
    answer(current, exercises[0])
    assert state("ready", "generating", ensure=True)["lessons"][0]["solved"] == 1
    assert generate.call_count == len(rows()) == 2

    visible = finish(second, upcoming="ready")["lessons"][0]
    assert visible["id"] == lesson["id"] and visible["solved"] == 1
    saved = rows()
    assert len(saved) == 2 and saved[0] == (lesson["id"], "ready") and saved[1][1] == "ready", saved
    next_id = saved[1][0]
    following = f"{LESSONS}/{next_id}"
    call("GET", following, 404)
    call("POST", following + "/start", 404)
    call("POST", following + "/attempts", 404, {"exercise_id": 1, "answer": exercises[0]["solution"]})
    login(student)
    assert state("ready", "ready", ensure=True)["lessons"] == [visible]
    assert call("GET", current)["exercises"][0]["solved"] is True
    call("POST", current + "/start")
    for task in exercises[1:-2]:
        answer(current, task)

    def attempts():
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            return db.execute("SELECT COUNT(*) FROM lesson_attempts").fetchone()[0]

    translation = call("GET", current)["exercises"][-2]
    assert translation["translation"] is True and "solution" not in translation
    payload = {"exercise_id": translation["exercise_id"], "answer": "In the evenings, I play video games."}
    before = attempts()
    with patch("parts.lesson_generation.gateway") as grade:
        call("POST", current + "/attempts", 409, payload)
        grade.assert_not_called()
        payload["ai_check"] = True
        grade.return_value = '{"verdict":"unsure","hint":""}'
        call("POST", current + "/attempts", 503, payload)
        assert attempts() == before
        grade.return_value = '{"verdict":"meaning_error","hint":"Check the time of day."}'
        wrong = call("POST", current + "/attempts", body=dict(payload, answer="I play video games in the morning."))
        assert not wrong["correct"] and "time of day" in wrong["feedback"]
        assert attempts() == before + 1 and not call("GET", current)["exercises"][-2]["solved"]
        grade.return_value = '{"verdict":"accept","hint":""}'
        passed = call("POST", current + "/attempts", body=payload)
        assert passed["correct"] and attempts() == before + 2 and grade.call_count == 3
    assert state("ready", "ready")["lessons"][0]["solved"] == len(exercises) - 1
    call("GET", following, 404)
    print("OK: translation accepts paraphrase, saves one attempt per verdict, none on uncertainty")

    # Восьмое задание пройдено. Одного объёма для зачёта девятого недостаточно.
    final = exercises[-1]
    assert final["kind"] == "writing"
    payload = {"exercise_id": final["exercise_id"], "answer": final["solution"]}
    before = attempts()
    with patch("parts.lesson_generation.gateway") as grade:
        for extra in ({}, {"ai_check": False}):
            call("POST", current + "/attempts", 409, {**payload, **extra})
        grade.assert_not_called()
        payload["ai_check"] = True
        grade.return_value = "Bad JSON"
        call("POST", current + "/attempts", 503, payload)
        assert attempts() == before
        grade.return_value = '{"grammar_score":100,"meaning_score":0,"errors":["Off topic."]}'
        failed_review = call("POST", current + "/attempts", body=payload)
        assert not failed_review["correct"] and "Off topic." in failed_review["feedback"]
        assert state("ready", "ready")["lessons"][0]["solved"] == 8
        call("GET", following, 404)
        grade.return_value = '{"grammar_score":80,"meaning_score":60,"errors":[]}'
        passed = call("POST", current + "/attempts", body=payload)
        assert passed["correct"] and "70/100" in passed["feedback"]
        assert attempts() == before + 2 and grade.call_count == 3
    print("OK: 8/9 until a graded pass, no credit by length or on service failure")
    active = state("ready")["lessons"][0]
    assert active["id"] == next_id and active["solved"] == 0
    login(student)
    assert state("ready", ensure=True)["lessons"] == [active]
    assert rows() == saved and generate.call_count == 2
    print("OK: profile trigger, one lesson ahead, saved progress, no early access or duplicate jobs")

    # Клиент без вызова /start. Первого ответа достаточно для запуска очереди.
    answer(following, exercises[0])
    assert third.started.wait(5), "The first answer did not schedule the next lesson"
    state("ready", "generating")
    active = finish(third, upcoming="ready")["lessons"][0]
    assert active["id"] == next_id and active["solved"] == 1
    assert generate.call_count == len(rows()) == 3

    # Имитируем ученика, заполнившего анкету до появления автоматических уроков.
    call("POST", "/api/auth/logout", 204)
    returning = register()
    state("empty")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""UPDATE users SET english_level='B2', learning_goal='study'
                      WHERE id=(SELECT max(id) FROM users)""")
    login(returning)
    assert failed.started.wait(5), "Login with an existing profile did not schedule a lesson"
    assert state("generating")["profile_level"] == "B2"
    finish(failed, "failed")
    state("failed", ensure=True)
    assert generate.call_count == 4
    call("POST", LESSONS, 202)
    assert retry.started.wait(5), "Manual retry did not restart generation"
    state("generating", ensure=True)
    recovered = finish(retry)["lessons"][0]
    assert recovered["level"] == "B2" and recovered["solved"] == 0
    assert generate.call_count == len(jobs)
    print("OK: first-answer trigger, existing profile on login, failed generation and manual retry")


def main():
    if len(sys.argv) != 2 or not __debug__:
        raise SystemExit(__doc__)
    sys.path.insert(0, str(WEB))
    with TemporaryDirectory() as folder:
        db = Path(folder).resolve() / "queue.sqlite3"
        for key in ("MULTILINGO_LOCAL_ONLY", "MULTILINGO_LOOPBACK_TEST"):
            os.environ.pop(key, None)
        os.environ.update(MULTILINGO_ACCOUNT_MODE="1", MULTILINGO_DB_PATH=str(db), ENGLISH_APP_DB_PATH=str(db),
                          MULTILINGO_BACKEND_DIR=str(Path(sys.argv[1]).resolve()), PUBLIC_HOST="testserver",
                          JWT_SECRET_KEY=secrets.token_urlsafe(48), MULTILINGO_LOGIN_KEY=secrets.token_urlsafe(48))
        jobs = [Generation(), Generation(), Generation(), Generation(fail=True), Generation()]
        pending = iter(jobs)

        def fake_generate(get_connection, user_id):
            return next(pending).run(get_connection, user_id)

        with patch("parts.lesson_generation.generate", side_effect=fake_generate) as generate:
            from app import app
            try:
                with TestClient(app, base_url="https://testserver") as client:
                    check(client, db, generate, jobs)
            finally:
                for job in jobs:
                    job.release.set()
                for thread in threading.enumerate():
                    if thread.name == "personal-lessons":
                        thread.join(timeout=5)
                        assert not thread.is_alive(), "Lesson queue did not stop"


if __name__ == "__main__":
    main()
