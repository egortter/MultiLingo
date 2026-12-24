"""Run from the root with python -B tests/check_accounts.py /path/to/backend."""
from contextlib import closing
import hmac
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient


PLACEMENT = "/api/me/placement"
LESSONS = "/api/my-lessons"


def check_placement(call, profile):
    from parts.placement_source import get_test_api

    test = get_test_api()
    page = call("GET", PLACEMENT, 200).json()
    assert page["version"] and len(page["questions"]) == len(test) == 40
    assert page["questions"] == [{k: q[k] for k in ("id", "question", "options")} for q in test]
    answers = [{"id": q["id"], "answer": q["correct"]} for q in test]
    payload = {"version": page["version"], "answers": answers}
    call("POST", PLACEMENT, 409, {**payload, "version": "out-of-date"})
    for change in ({"user_id": 2}, {"level": "C1"}, {"answers": answers[:-1]},
                   {"answers": answers[1:] + answers[1:2]},
                   {"answers": [{**answers[0], "correct": "A"}, *answers[1:]]},
                   {"answers": [{**answers[0], "id": 41}, *answers[1:]]},
                   {"answers": [{**answers[0], "answer": "D"}, *answers[1:]]}):
        call("POST", PLACEMENT, 422, {**payload, **change})
    assert call("GET", "/api/me", 200).json() == profile
    call("PUT", "/api/me", 200, {"avatar": "misty"})
    call("PUT", "/api/me", 422, {"avatar": "ember", "goal": "work", "interests": []})
    call("PUT", "/api/me", 422, {"avatar": "misty", "english_level": "A2"})
    assert call("GET", "/api/me", 200).json() == {**profile, "avatar": "misty"}

    # Ровно порог для каждого блока. Один пропущенный ответ останавливает
    # повышение, даже если на все более сложные вопросы ответили хорошо.
    thresholds = {"A1": 5, "A2": 5, "B1": 6, "B2": 6, "C1": 3}
    for missed, level in zip([*thresholds, None], ["A1", *thresholds]):
        by_level = {k: {"total": 0, "correct": n - int(k == missed)} for k, n in thresholds.items()}
        for entry, q in zip(answers, test):
            block = by_level[q["level"]]
            block["total"] += 1
            entry["answer"] = q["correct"] if block["total"] <= block["correct"] else None
        result = call("POST", PLACEMENT, 200, payload).json()
        assert result["level"] == level and result["by_level"] == by_level
        assert [m["id"] for m in result["mistakes"]] == [e["id"] for e in answers if e["answer"] is None]
        assert all(m["selected"] is None and m["explanation"] for m in result["mistakes"])
        visible = {} if level in ("A1", "A2") else {"avatar": "misty"}
        assert result.get("avatar") == visible.get("avatar")
        assert call("GET", "/api/me", 200).json() == {**profile, "english_level": level, **visible}
        assert call("GET", "/api/auth/session", 200).json() == {"authenticated": True, **visible}
        if level == "A2":
            call("PUT", "/api/me", 422, {"avatar": "misty"})
    return payload


def check_personal_lesson(call, path):
    from parts.lesson_tasks import normalize
    from parts.personal_lessons import save_lesson

    # Данные только в изолированной тестовой базе. Имитируем старые записи,
    # в том числе пример A2 и урок другого уровня после пересдачи теста.
    initial = call("GET", LESSONS, 200).json()
    assert initial["lessons"] == [] and initial["profile_level"] == "C1"
    fixture = Path(__file__).resolve().parents[1] / "web_demo/parts/sample_lesson.json"
    lesson = normalize(json.loads(fixture.read_text(encoding="utf-8")))
    with closing(sqlite3.connect(path)) as db, db:
        owner = db.execute("SELECT id FROM users").fetchone()[0]

        def save(source, level):
            row = db.execute("INSERT INTO personal_lessons(user_id,source,status) VALUES (?,?,'building')",
                             (owner, source))
            save_lesson(db, row.lastrowid, owner, dict(lesson, level=level))
            return row.lastrowid

        demo = save("sample", "A2")
        save("generated", "B1")
    assert call("GET", LESSONS, 200).json()["lessons"] == []
    call("GET", f"{LESSONS}/{demo}", 404)
    with closing(sqlite3.connect(path)) as db, db:
        save("generated", "C1")
        latest = save("generated", "C1")
    current = call("GET", LESSONS, 200).json()
    assert current["profile_level"] == "C1"
    assert [r["id"] for r in current["lessons"]] == [latest]
    assert current["lessons"][0]["source"] == "generated"
    assert current["lessons"][0]["level"] == "C1"
    call("POST", LESSONS + "/sample", 405)
    call("POST", LESSONS, 422, {"level": "A2"})
    url = f"{LESSONS}/{latest}"
    tasks = call("GET", url, 200).json()["exercises"]
    assert len(tasks) == current["lessons"][0]["total"] == 9
    private = {"answer", "solution", "correct", "data", "explanation", "error_explanation"}
    assert all(not t["solved"] and not private & t.keys() for t in tasks)
    first = tasks[0]
    assert first["kind"] == "single"
    options = first["choices"]
    correct = next(c["id"] for c in options if c["text"] == "level")
    wrong = next(c["id"] for c in options if c["id"] != correct)
    payload = {"exercise_id": first["exercise_id"], "answer": correct, "duration_seconds": 12}
    for invalid in ({"user_id": 2}, {"duration_seconds": -1}, {"exercise_id": True}, {"answer": [correct]}):
        call("POST", url + "/attempts", 422, {**payload, **invalid})

    for choice, expected in ((wrong, False), (correct, True)):
        result = call("POST", url + "/attempts", 200, {**payload, "answer": choice}).json()
        assert result["correct"] is expected and result["feedback"]
        assert call("GET", url, 200).json()["exercises"][0]["solved"] is expected
        assert call("GET", LESSONS, 200).json()["lessons"][0]["solved"] == int(expected)

    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        owner = db.execute("SELECT id FROM users").fetchone()[0]
        attempts = db.execute("""
            SELECT a.user_id, a.score, a.duration_seconds FROM attempts a
            JOIN lesson_attempts l ON a.id=l.attempt_id AND a.user_id=l.user_id
            WHERE a.activity_type = 'vocabulary' ORDER BY a.id
        """).fetchall()
        assert attempts == [(owner, 0, 12), (owner, 1, 12)]
        goals = db.execute("""
            SELECT user_id, attempts_count, correct_count, wrong_count FROM goals
            WHERE item_type = 'word' AND item_key = 'level'
        """).fetchall()
        assert goals == [(owner, 2, 1, 1)]

        # Совпадает только score → счёт. Один балл из пяти не закрывает задание.
        pairs = tasks[2]
        assert pairs["kind"] == "pairs"
        before = db.execute("SELECT max(id) FROM attempts").fetchone()[0]
        submission = {"exercise_id": pairs["exercise_id"], "answer": list("abcde"), "duration_seconds": 19}
        call("POST", url + "/attempts", 422, {**submission, "answer": list("abcdd")})
        result = call("POST", url + "/attempts", 200, submission).json()
        assert result["correct"] is False and "1 of 5" in result["feedback"]
        assert call("GET", url, 200).json()["exercises"][2]["solved"] is False
        assert call("GET", LESSONS, 200).json()["lessons"][0]["solved"] == 1
        saved = db.execute("""
            SELECT a.user_id, l.lesson_id, l.exercise_id, a.score, a.max_score, a.duration_seconds
            FROM attempts a LEFT JOIN lesson_attempts l ON a.id=l.attempt_id AND a.user_id=l.user_id
            WHERE a.id > ?
        """, (before,)).fetchall()
        assert saved == [(owner, latest, pairs["exercise_id"], 0, 1, 19)]
        observed = db.execute("""
            SELECT item_key, is_correct FROM observations
            WHERE user_id=? AND attempt_id>? AND item_type='word' ORDER BY item_key
        """, (owner, before)).fetchall()
        assert observed == [("character", 0), ("game", 0), ("level", 0), ("play", 0), ("score", 1)]
    grammar = tasks[3]
    wrong = {"exercise_id": grammar["exercise_id"], "answer": grammar["passage"]}
    call("POST", url + "/attempts", 422, {**wrong, "explanation": "Override"})
    result = call("POST", url + "/attempts", 200, wrong).json()
    assert not result["correct"] and "base form" in result["feedback"]
    ticket = {"ticket": result["explanation_ticket"]}
    tip = {"mistake": "went", "correction": "go", "reason": "After didn’t, use the base form of go."}
    before = call("GET", "/api/me/progress", 200).json()
    with patch("parts.lesson_generation.gateway", return_value=json.dumps(tip)) as gateway:
        assert call("POST", "/api/grammar/feedback", 200, ticket).json() == {"explanation": tip}
        assert grammar["passage"] in gateway.call_args.args[0]
        call("POST", "/api/grammar/feedback", 404, ticket)
        gateway.assert_called_once()
    assert call("GET", "/api/me/progress", 200).json() == before
    assert "base form" not in call("GET", url, 200).text
    assert call("GET", LESSONS, 200).json()["lessons"][0]["solved"] == 1
    return url, payload


def check(client, path):
    def call(method, route, code, body=None):
        result = client.request(method, route, json=body)
        if result.status_code != code:
            raise AssertionError(f"{route}: HTTP {result.status_code}, expected {code}")
        return result

    for url in ("/auth.html", "/src/auth.js", "/src/api.js"):
        call("GET", url, 200)
    for url in ("/api/auth/session", "/api/me", "/api/vocabulary", "/api/me/progress", "/api/course",
                "/api/v1/stats", "/api/v1/stats/daily", PLACEMENT, LESSONS):
        call("GET", url, 401)
    call("POST", LESSONS, 401)
    call("POST", "/api/grammar/feedback", 401, {"ticket": "a" * 32})
    assert client.get("/api/me", headers={"cookie": "multilingo_demo=guest"}).status_code == 401
    route = "/api/games/snake"
    call("POST", route + "/check", 401, {"round_id": "a" * 32, "moves": "r" * 13})
    student = {"login": "test_" + secrets.token_hex(5), "password": secrets.token_urlsafe(24)}
    assert client.post("/api/auth/register", json=student,
                       headers={"Origin": "https://elsewhere.invalid"}).status_code == 403
    call("POST", "/api/auth/login", 401, student)
    short = call("POST", "/api/auth/register", 422, {**student, "password": "short"})
    assert "short" not in short.text
    print("OK: form, anonymous access, invalid login and short password")

    first = client.post("/api/auth/register", json=student)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("SELECT login_hash, password_hash FROM users").fetchall()
        sessions = db.execute("SELECT count(*) FROM sessions").fetchone()[0]
        if rows:
            lookup, stored = rows[0]
            expected = hmac.new(os.environ["MULTILINGO_LOGIN_KEY"].encode(),
                                student["login"].encode(), "sha256").hexdigest()
            assert lookup == hmac.new(os.environ["JWT_SECRET_KEY"].encode(), expected.encode(), "sha256").hexdigest()
            assert student["password"] != stored
        print(f"Registration HTTP {first.status_code}, users={len(rows)}, sessions={sessions}")
    if first.status_code != 201:
        assert "multilingo_session" not in client.cookies
        call("GET", "/api/auth/session", 401)
        raise AssertionError("Registration failed. Check the backend session creation.")
    assert first.json() == {"authenticated": True}
    token = call("GET", route + "?demo=true", 200).json()["round_id"]
    replay = {"round_id": token, "moves": "r" * 13}
    assert call("POST", route + "/check", 200, replay).json() == {
        "status": "lost", "score": 0, "reason": "wall",
    }
    call("POST", "/api/auth/register", 409, {**student, "login": " " + student["login"].upper() + " "})
    assert {"secure", "httponly", "samesite=strict"} <= {
        item.strip().lower() for item in first.headers["set-cookie"].split(";")}
    assert call("GET", "/api/auth/session", 200).json() == {"authenticated": True}
    assert call("GET", "/api/me", 200).json() == {}
    profile = {"goal": "travel", "display_name": "Rook", "native_language": "Русский",
                   "english_level": "B1", "study_frequency": "3 раза в неделю", "interests": ["music", "sport"]}
    call("PUT", "/api/me", 422, {"occupation": "school", "hobbies": "example"})
    call("PUT", "/api/me", 200, profile)
    placement = check_placement(call, profile)
    profile = {**profile, "english_level": "C1", "avatar": "misty"}
    for letter in ("a", "b", "b"):
        call("POST", "/api/attempts", 200, {"exercise_id": 1, "answer": letter})
    expected = {"attempts": 3, "correct": 2, "solved": 1}
    assert call("GET", "/api/me/progress", 200).json() == expected

    def completed():
        return [task["exercise_id"] for task in call("GET", "/api/course", 200).json() if task["solved"]]

    assert completed() == []
    answer = {"exercise_id": 109, "answer": ["a", "d", "e"]}
    for invalid in (-1, 3601, True, 0.5):
        call("POST", "/api/attempts", 422, {**answer, "duration_seconds": invalid})
    call("POST", "/api/attempts", 200, {**answer, "duration_seconds": 23})
    stats = call("GET", "/api/v1/stats", 200).json()
    assert stats["total_seconds"] == stats["week_seconds"] == stats["month_seconds"] == 27
    assert stats["current_streak_days"] == stats["best_streak_days"] == 1
    assert stats["profile_level"] == "C1"
    assert stats["overall"]["count"] == 5 and stats["overall"]["scored_count"] == 4
    assert stats["overall"]["avg_score_percent"] == 75
    assert stats["activity_labels"]["vocabulary"] == "Vocabulary"
    assert stats["activities"]["vocabulary"]["count"] == 3
    assert stats["activities"]["reading"]["avg_score_percent"] == 100
    assert stats["activities"]["minigame_snake"]["avg_score_percent"] is None
    earned = {a["code"] for a in stats["achievements"] if a["unlocked"]}
    assert {"snake_first", "profile_complete", "first_attempt", "perfect_attempt"} <= earned
    assert "all_rounder" not in earned
    daily = call("GET", "/api/v1/stats/daily?days=1", 200).json()
    assert stats["daily"] == daily
    assert len(daily) == 3 and all(r["day"] == stats["today"] and "user_id" not in r for r in daily)
    assert sum(r["attempts_count"] for r in daily) == 5
    for invalid in (0, 366):
        call("GET", f"/api/v1/stats/daily?days={invalid}", 422)
    assert completed() == [109]
    expected = {"attempts": 4, "correct": 3, "solved": 2}
    lesson_url, personal = check_personal_lesson(call, path)
    old = client.cookies["multilingo_session"]
    call("POST", "/api/auth/logout", 204)
    assert client.get("/api/me", headers={"cookie": f"multilingo_session={old}"}).status_code == 401
    call("POST", PLACEMENT, 401, placement)
    call("GET", lesson_url, 401)
    call("POST", lesson_url + "/attempts", 401, personal)
    other = {"login": "other_" + secrets.token_hex(5), "password": secrets.token_urlsafe(24)}
    call("POST", "/api/auth/register", 201, other)
    call("POST", route + "/check", 410, replay)
    call("POST", PLACEMENT, 409, placement)
    assert call("GET", LESSONS, 200).json()["lessons"] == []
    call("GET", lesson_url, 404)
    call("POST", lesson_url + "/attempts", 404, personal)
    assert call("GET", "/api/me", 200).json() == {}
    assert call("GET", "/api/auth/session", 200).json() == {"authenticated": True}
    call("PUT", "/api/me", 422, {"avatar": "misty"})
    call("PUT", "/api/me", 422, {"user_id": 1, "avatar": "maple"})
    call("PUT", "/api/me", 200, {"avatar": "maple"})
    assert call("GET", "/api/me", 200).json() == {"avatar": "maple"}
    assert call("GET", "/api/auth/session", 200).json() == {"authenticated": True, "avatar": "maple"}
    assert call("GET", "/api/me/progress", 200).json()["attempts"] == 0
    assert completed() == []
    assert call("GET", "/api/v1/stats?user_id=1", 200).json()["activities"] == {}
    assert call("GET", "/api/v1/stats/daily?user_id=1", 200).json() == []
    call("POST", "/api/auth/logout", 204)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        assert db.execute("SELECT english_level FROM users ORDER BY id").fetchall() == [("C1",), ("A1",)]
    print("OK: placement thresholds, retakes, profile fields and session isolation")
    login = call("POST", "/api/auth/login", 200, {**student, "login": student["login"].upper()})
    assert login.json() == {"authenticated": True}
    assert call("GET", "/api/auth/session", 200).json() == {"authenticated": True, "avatar": "misty"}
    assert call("GET", "/api/me", 200).json() == profile
    assert call("GET", "/api/me/progress", 200).json() == expected
    assert completed() == [109]
    assert call("GET", LESSONS, 200).json()["lessons"][0]["solved"] == 1
    assert call("GET", lesson_url, 200).json()["exercises"][0]["solved"] is True
    print("OK: personal lesson, attempts, word goal, progress after re-login and owner isolation")
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute("UPDATE sessions SET expires_at = '2000-01-01T00:00:00Z' WHERE revoked_at IS NULL")
    call("GET", "/api/auth/session", 401)
    call("GET", "/api/v1/stats", 401)
    print("OK: two students, lesson, stats, revocation, re-login and expiry")


def main():
    if len(sys.argv) != 2 or not __debug__:
        raise SystemExit(__doc__)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web_demo"))
    with TemporaryDirectory() as folder:
        db = Path(folder).resolve() / "check.sqlite3"
        os.environ.update(MULTILINGO_LOCAL_ONLY="1", MULTILINGO_ACCOUNT_MODE="1", MULTILINGO_DB_PATH=str(db), ENGLISH_APP_DB_PATH=str(db),
                          MULTILINGO_BACKEND_DIR=str(Path(sys.argv[1]).resolve()),
                          JWT_SECRET_KEY=secrets.token_urlsafe(48), PUBLIC_HOST="testserver",
                          MULTILINGO_LOGIN_KEY=secrets.token_urlsafe(48))
        from app import app
        with TestClient(app, base_url="https://testserver") as client:
            check(client, db)


if __name__ == "__main__":
    main()
