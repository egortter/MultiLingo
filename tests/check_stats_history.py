"""Check the first start with pre-existing attempts. No server or real database required."""
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import secrets
import sys
import tempfile

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "web_demo"))


def main():
    if len(sys.argv) != 2 or not __debug__:
        raise SystemExit("Pass the backend checkout path, without -O")
    with tempfile.TemporaryDirectory() as temp:
        path = str(Path(temp).resolve() / "data.sqlite3")
        os.environ.update(MULTILINGO_ACCOUNT_MODE="1", ENGLISH_APP_DB_PATH=path, MULTILINGO_DB_PATH=path,
                          MULTILINGO_BACKEND_DIR=str(Path(sys.argv[1]).resolve()),
                          JWT_SECRET_KEY=secrets.token_urlsafe(48), MULTILINGO_LOGIN_KEY=secrets.token_urlsafe(48))
        from accounts import load_backend, initialize
        backend = load_backend()
        backend.init_db()
        today = datetime.now(timezone.utc).date()

        def timestamp(days):
            return (today - timedelta(days=days)).isoformat() + "T12:00:00Z"

        with backend.get_connection() as db:
            db.execute("DROP TABLE daily_stats")
            db.execute("DROP TABLE user_streaks")
            db.executemany("INSERT INTO users (id,login_hash,password_hash) VALUES(?,?,'unusable')",
                           [(1, "test1"), (2, "test2")])
            db.executemany("""
                INSERT INTO attempts(user_id, activity_type, score, max_score, duration_seconds, created_at)
                VALUES (?, 'lesson:101', ?, ?, ?, ?)
            """, [(1, 1, 2, 20, timestamp(7)), (1, 1, 1, 0, timestamp(6)),
                  (1, 0, 1, 0, timestamp(5)), (1, None, None, 0, timestamp(1)),
                  (1, 1, 2, 0, timestamp(1)), (2, 1, 1, 15, timestamp(3))])

        from app import app, current_user
        data = initialize(backend)  # second start must not double-count
        app.dependency_overrides[current_user] = lambda: 1
        with TestClient(app, base_url="https://testserver") as client:
            daily = client.get("/api/v1/stats/daily?days=7").json()
            assert len(daily) == 3 and daily[0]["day"] == timestamp(6)[:10]
            assert daily[-1]["attempts_count"] == 2 and daily[-1]["score_max_count"] == 1
            assert daily[-1]["score_sum"] == 50 and daily[-1]["total_seconds"] == 0
            stats = client.get("/api/v1/stats").json()
            assert stats["week_seconds"] == 0 and stats["total_seconds"] == 20
            assert stats["current_streak_days"] == 1 and stats["best_streak_days"] == 3
            data.save_attempt(1, 101, True, 9)
            stats = client.get("/api/v1/stats").json()
            assert stats["total_seconds"] == 29 and stats["current_streak_days"] == 2
            assert stats["activities"]["lesson:101"]["count"] == 6
            app.dependency_overrides[current_user] = lambda: 2
            other = client.get("/api/v1/stats").json()
            assert other["current_streak_days"] == 0 and other["best_streak_days"] == 1
            assert other["total_seconds"] == 15
        print("OK: historical days, UTC window, scores, streaks, repeat startup and new attempts")


if __name__ == "__main__":
    main()
