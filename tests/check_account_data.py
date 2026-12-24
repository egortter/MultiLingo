"""Run against the backend branch to check storage separately from signing in."""
from contextlib import closing
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "web_demo"))
sys.path.insert(0, str(ROOT / "ops"))
from accounts import load_backend, initialize
from backup import snapshot, validate


def main():
    if len(sys.argv) != 2 or not __debug__:
        raise SystemExit("Pass a path to the backend checkout, without -O")
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp).resolve() / "data.sqlite3"
        os.environ.update(ENGLISH_APP_DB_PATH=str(path), MULTILINGO_DB_PATH=str(path),
                          MULTILINGO_BACKEND_DIR=str(Path(sys.argv[1]).resolve()),
                          JWT_SECRET_KEY=secrets.token_urlsafe(48))
        backend = load_backend()
        # Two students from an older database without the avatar table.
        backend.init_db()
        with closing(sqlite3.connect(path)) as db:
            assert not any(validate(db).values())
        with backend.get_connection() as db:
            db.executemany("INSERT INTO users (id,login_hash,password_hash) VALUES(?,?,'unusable')",
                           [(1, "test1"), (2, "test2")])
        data = initialize(backend)
        assert data.get_profile(1) == data.get_profile(2) == {}
        profile = {"goal": "travel", "display_name": "Rook", "native_language": "Русский",
                   "english_level": "B1", "study_frequency": "3 раза в неделю", "interests": ["music", "sport"],
                   "avatar": "misty"}
        data.save_profile(1, profile)
        assert data.get_profile(1) == profile and data.get_profile(2) == {}
        with backend.get_connection() as db:
            db.execute("INSERT INTO interests(user_id, name, priority) VALUES (1,'chess',4)")
        data.save_profile(1, {"interests": ["sport"]})
        assert any(i["name"] == "chess" and i["priority"] == 4 for i in backend.get_interests({"id": 1}))
        assert data.get_profile(1)["goal"] == "travel"
        assert data.get_profile(1)["interests"] == ["sport"]
        for correct in (False, True, True):
            data.save_attempt(1, 1, correct)
        data = initialize(backend)
        assert data.get_profile(1) == {**profile, "interests": ["sport"]}
        assert data.get_progress(1) == {"attempts": 3, "correct": 2, "solved": 1}
        assert data.get_progress(2) == {"attempts": 0, "correct": 0, "solved": 0}
        with backend.get_connection() as db:
            row = db.execute("SELECT correct_count,wrong_count FROM goals WHERE user_id=1").fetchone()
            assert tuple(row) == (2, 1)
            snapshot(path, path.parent)
        copy, = path.parent.glob("site-*.sqlite3")
        with closing(sqlite3.connect(copy.as_uri() + "?mode=ro", uri=True)) as db:
            assert db.execute("SELECT user_id, avatar FROM user_avatars").fetchall() == [(1, "misty")]
            assert validate(db) == {"users": 2, "sessions": 0,
                                    "interests": 2, "attempts": 3, "observations": 3, "goals": 1}
        print("Profiles, progress, two owners and restored snapshot OK. No login simulated.")


if __name__ == "__main__":
    main()
