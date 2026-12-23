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
            assert stats["activities"]["vocabulary"]["count"] == 6
            assert data.get_progress(1) == {"attempts": 6, "correct": 4, "solved": 1}
            assert data.solved_exercises(1) == {101}
            # Тот же тип мог уже встретиться в личном уроке. Смешиваем
            # оцениваемые и неоцениваемые попытки, включая нулевую точность.
            data.save_attempt(1, 102, False, 8)
            data.save_attempt(1, 103, True, 5)
            data.save_attempt(1, 104, False, 2)
            data.save_activity(1, "vocabulary", 11)
            stats = client.get("/api/v1/stats").json()
            assert list(stats["activities"]) == ["vocabulary"]
            assert stats["activities"]["vocabulary"] == stats["overall"]
            assert stats["overall"]["active_days"] == 5
            assert stats["overall"]["avg_score_percent"] == 50
            assert stats["overall"]["total_seconds"] == 55
            assert stats["overall"]["count"] == 10 and stats["overall"]["scored_count"] == 8
            assert all(r["activity_type"] == "vocabulary" for r in stats["daily"])
            assert stats["daily"][-1]["attempts_count"] == 5
            badges = {a["code"]: a for a in stats["achievements"]}
            assert badges["vocab_50"]["progress"]["current"] == 10
            assert not badges["all_rounder"]["unlocked"]
            for kind in ("speaking", "flashcards", "minigame_snake", "minigame_wordblast"):
                data.save_activity(1, kind, 6)
            data.save_activity(1, "listening", 30, 3, 4)
            for number in (105, 108, 110):
                data.save_attempt(1, number, True, 5)
            report = client.get("/api/v1/stats").json()
            assert len(report["activities"]) == len(report["activity_labels"]) == 9
            assert sum(r["count"] for r in report["activities"].values()) == report["overall"]["count"] == 18
            assert report["overall"]["avg_score_percent"] == 64.58
            assert report["activities"]["speaking"]["avg_score_percent"] is None
            assert report["activities"]["listening"]["avg_score_percent"] == 75
            assert report["activities"]["writing"]["total_seconds"] == 5
            assert report["overall"]["total_seconds"] == 124
            assert report["overall"]["active_days"] == 5
            earned = {a["code"] for a in report["achievements"] if a["unlocked"]}
            assert {"all_types_day", "all_rounder", "speaker_1", "snake_first", "wordblast_first"} <= earned
            assert data.solved_exercises(1) == {101, 103, 105, 108, 110}
            assert backend._activity_group("lesson:999") == "other"
            from parts.course import get_course
            for item in get_course(set()):
                key = f"lesson:{item['exercise_id']}"
                assert backend._activity_group(key) == item["section_label"].lower()
            with backend.get_connection() as db:
                assert db.execute("SELECT COUNT(*) FROM attempts WHERE activity_type='lesson:101'").fetchone()[0] == 6
            app.dependency_overrides[current_user] = lambda: 2
            other = client.get("/api/v1/stats").json()
            assert other["current_streak_days"] == 0 and other["best_streak_days"] == 1
            assert other["total_seconds"] == 15
        print("OK: historical days, UTC window, scores, streaks, repeat startup and new attempts")


if __name__ == "__main__":
    main()
