"""Exercise the previous pilot schema, data isolation, restart and session expiry."""
from contextlib import closing
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile
import subprocess

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ops"))
sys.path.insert(0, str(ROOT / "web_demo"))
from upgrade_empty_users import upgrade
from fastapi.testclient import TestClient


def resume():
    from app import app
    with TestClient(app, base_url="https://testserver") as c:
        c.cookies.set("multilingo_session", sys.stdin.readline().strip())
        assert c.get("/api/auth/session").status_code == 200
        assert c.get("/api/me").json()["goal"] == "travel"
        assert c.get("/api/me/progress").json()["attempts"] == 1
        assert c.post("/api/auth/logout").status_code == 204


def main():
    if len(sys.argv) != 2 or not __debug__:
        raise SystemExit("Pass a path to the backend checkout, without -O")
    source = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as d:
        path = Path(d).resolve() / "empty.sqlite3"
        os.environ.update(MULTILINGO_ACCOUNT_MODE="1", ENGLISH_APP_DB_PATH=str(path),
                          MULTILINGO_DB_PATH=str(path), MULTILINGO_BACKEND_DIR=str(source),
                          MULTILINGO_LOGIN_KEY=secrets.token_urlsafe(48), PUBLIC_HOST="testserver",
                          JWT_SECRET_KEY=secrets.token_urlsafe(48))
        from accounts import load_backend, initialize
        from inspect_db import SAMPLE_SQL
        backend = load_backend()
        # The old pilot had email instead of login_hash and login.
        old = SAMPLE_SQL.split("INSERT INTO users")[0].replace(
            "login_hash TEXT NOT NULL UNIQUE,\n    login TEXT NOT NULL,",
            "email TEXT NOT NULL COLLATE NOCASE UNIQUE,")
        with closing(sqlite3.connect(path)) as db:
            db.executescript(old)
            db.execute("INSERT INTO users(email, password_hash) VALUES ('sample', 'unusable')")
            db.commit()
            try:
                upgrade(path)
            except RuntimeError as err:
                assert "empty pilot" in str(err)
            else:
                raise AssertionError("Nonempty database must be refused")
            assert db.execute("SELECT email FROM users").fetchone() == ("sample",)
            db.execute("DELETE FROM users WHERE email = 'sample'")
            db.commit()
        assert upgrade(path) and not upgrade(path)
        initialize(backend)
        from app import app
        account = {"login": "test_" + secrets.token_hex(5), "password": secrets.token_urlsafe(24)}
        with TestClient(app, base_url="https://testserver") as c:
            assert c.post("/api/auth/register", json=account).status_code == 201
            assert c.put("/api/me", json={"goal": "travel"}).status_code == 200
            assert c.post("/api/attempts", json={"exercise_id": 1, "answer": "b"}).status_code == 200
            subprocess.run([sys.executable, "-I", "-B", __file__, "--resume"],
                           text=True, input=c.cookies["multilingo_session"], check=True, timeout=25)
            assert c.get("/api/me").status_code == 401
        print("OK: refused nonempty DB, upgrade, second process, logout and revocation")


if __name__ == "__main__":
    if sys.argv[1:] == ["--resume"]:
        resume()
    else:
        main()
