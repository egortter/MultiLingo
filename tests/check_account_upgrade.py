"""Test upgrade_profiles.py with synthetic data and SQL from the pinned backend."""
import ast
from contextlib import closing
import hmac
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import tempfile


def main():
    if len(sys.argv) != 2 or not __debug__:
        raise SystemExit("Pass a path to the backend checkout, without -O")
    api = Path(sys.argv[1]).resolve() / "app" / "db.py"
    script = Path(__file__).resolve().parents[1] / "ops" / "upgrade_profiles.py"
    if not script.exists():
        script = Path(__file__).with_name("upgrade_profiles.py")
    # Read the actual table definitions without loading the student's .env or starting a server.
    tree = ast.parse(api.read_text(encoding="utf-8"))
    ddl, = [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)
            and isinstance(node.value, str) and "CREATE TABLE IF NOT EXISTS users" in node.value]
    key = secrets.token_urlsafe(48)
    tag = secrets.token_hex(32)
    lookup = hmac.new(key.encode(), tag.encode(), "sha256").hexdigest()
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "before.sqlite3"
        dest = Path(folder) / "after.sqlite3"

        def run(secret):
            return subprocess.run([sys.executable, "-I", "-B", str(script), str(source), str(dest)],
                                  env=dict(os.environ, JWT_SECRET_KEY=secret), text=True,
                                  capture_output=True, timeout=30)

        with closing(sqlite3.connect(source)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript(ddl)
            # В исходной схеме до переноса анкет витрин ещё не было.
            db.execute("DROP TABLE IF EXISTS daily_stats")
            db.execute("DROP TABLE IF EXISTS user_streaks")
            db.execute("ALTER TABLE users ADD COLUMN login TEXT NOT NULL")
            db.execute("CREATE TABLE web_profiles (user_id INTEGER PRIMARY KEY REFERENCES users(id) "
                       "ON DELETE CASCADE, occupation TEXT, hobbies TEXT NOT NULL DEFAULT '')")
            db.execute("INSERT INTO users(id,login,login_hash,password_hash,learning_goal) "
                       "VALUES(2,?,?,'unusable','study')", (tag, lookup))
            db.execute("INSERT INTO web_profiles VALUES(2,'school','chess')")
            db.execute("INSERT INTO interests(user_id,name) VALUES(2,'music')")
            db.execute("INSERT INTO sessions(user_id,token_hash,expires_at) VALUES(2,'dummy','2030-01-01')")
            db.execute("INSERT INTO attempts(id,user_id,activity_type) VALUES(3,2,'lesson:1')")
            db.execute("INSERT INTO observations(user_id,attempt_id,item_type,item_key,display,is_correct) "
                       "VALUES(2,3,'topic','lesson:1','Lesson',1)")
            db.execute("INSERT INTO goals(user_id,item_type,item_key,display) VALUES(2,'topic','lesson:1','Lesson')")
            db.execute("UPDATE sqlite_sequence SET seq=15 WHERE name='users'")
            db.commit()
            before = list(db.iterdump())
            bad = run(secrets.token_urlsafe(48))
            assert bad.returncode and "Wrong lookup key" in bad.stderr and not dest.exists()
            good = run(key)
            assert good.returncode == 0, good.stderr
            assert not any(token in good.stdout + bad.stderr for token in (tag, lookup, key))
            assert list(db.iterdump()) == before
            assert db.execute("SELECT hobbies FROM web_profiles").fetchone() == ("chess",)
        assert dest.stat().st_mode & 0o777 == 0o600
        saved = dest.read_bytes()
        assert run(key).returncode and dest.read_bytes() == saved
        with closing(sqlite3.connect(dest)) as db:
            assert "login" not in {r[1] for r in db.execute("PRAGMA table_info(users)")}
            assert db.execute("SELECT id, login_hash FROM users").fetchall() == [(2, lookup)]
            assert not db.execute("SELECT 1 FROM sqlite_schema WHERE name='web_profiles'").fetchone()
            assert db.execute("SELECT token_hash FROM sessions WHERE user_id=2").fetchone() == ("dummy",)
            db.execute("INSERT INTO users(login_hash,password_hash) VALUES('next','unusable')")
            assert db.execute("SELECT last_insert_rowid()").fetchone() == (16,)
            assert not db.execute("PRAGMA foreign_key_check").fetchone()
    print("OK: private copy, preserved records and counters, rejected wrong key and overwrite")


if __name__ == "__main__":
    main()
