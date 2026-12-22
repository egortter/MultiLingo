"""Run from the root with python -B tests/check_accounts.py /path/to/backend."""
from contextlib import closing
import hmac
import os
from pathlib import Path
import secrets
import sqlite3
import sys
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient


def check(client, path):
    def call(method, route, code, body=None):
        result = client.request(method, route, json=body)
        if result.status_code != code:
            raise AssertionError(f"{route}: HTTP {result.status_code}, expected {code}")
        return result

    for url in ("/auth.html", "/src/auth.js", "/src/api.js"):
        call("GET", url, 200)
    for url in ("/api/auth/session", "/api/me", "/api/vocabulary", "/api/me/progress", "/api/course"):
        call("GET", url, 401)
    assert client.get("/api/me", headers={"cookie": "multilingo_demo=guest"}).status_code == 401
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
    call("POST", "/api/auth/register", 409, {**student, "login": " " + student["login"].upper() + " "})
    assert {"secure", "httponly", "samesite=strict"} <= {
        item.strip().lower() for item in first.headers["set-cookie"].split(";")}
    call("GET", "/api/auth/session", 200)
    assert call("GET", "/api/me", 200).json() == {}
    profile = {"goal": "travel", "display_name": "Rook", "native_language": "Русский",
                   "english_level": "B1", "study_frequency": "3 раза в неделю", "interests": ["music", "sport"]}
    call("PUT", "/api/me", 422, {"occupation": "school", "hobbies": "example"})
    call("PUT", "/api/me", 200, profile)
    for letter in ("a", "b", "b"):
        call("POST", "/api/attempts", 200, {"exercise_id": 1, "answer": letter})
    expected = {"attempts": 3, "correct": 2, "solved": 1}
    assert call("GET", "/api/me/progress", 200).json() == expected

    def completed():
        return [task["exercise_id"] for task in call("GET", "/api/course", 200).json() if task["solved"]]

    assert completed() == []
    call("POST", "/api/attempts", 200, {"exercise_id": 109, "answer": ["a", "d", "e"]})
    assert completed() == [109]
    expected = {"attempts": 4, "correct": 3, "solved": 2}
    old = client.cookies["multilingo_session"]
    call("POST", "/api/auth/logout", 204)
    assert client.get("/api/me", headers={"cookie": f"multilingo_session={old}"}).status_code == 401
    other = {"login": "other_" + secrets.token_hex(5), "password": secrets.token_urlsafe(24)}
    call("POST", "/api/auth/register", 201, other)
    assert call("GET", "/api/me", 200).json() == {}
    assert call("GET", "/api/me/progress", 200).json()["attempts"] == 0
    assert completed() == []
    call("POST", "/api/auth/logout", 204)
    call("POST", "/api/auth/login", 200, {**student, "login": student["login"].upper()})
    assert call("GET", "/api/me", 200).json() == profile
    assert call("GET", "/api/me/progress", 200).json() == expected
    assert completed() == [109]
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute("UPDATE sessions SET expires_at = '2000-01-01T00:00:00Z' WHERE revoked_at IS NULL")
    call("GET", "/api/auth/session", 401)
    print("OK: two students, lesson, revocation, re-login and expiry")


def main():
    if len(sys.argv) != 2 or not __debug__:
        raise SystemExit(__doc__)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web_demo"))
    with TemporaryDirectory() as folder:
        db = Path(folder).resolve() / "check.sqlite3"
        os.environ.update(MULTILINGO_ACCOUNT_MODE="1", MULTILINGO_DB_PATH=str(db), ENGLISH_APP_DB_PATH=str(db),
                          MULTILINGO_BACKEND_DIR=str(Path(sys.argv[1]).resolve()),
                          JWT_SECRET_KEY=secrets.token_urlsafe(48), PUBLIC_HOST="testserver",
                          MULTILINGO_LOGIN_KEY=secrets.token_urlsafe(48))
        from app import app
        with TestClient(app, base_url="https://testserver") as client:
            check(client, db)


if __name__ == "__main__":
    main()
