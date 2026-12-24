"""python -I -B tests/check_progress_awards.py /path/to/backend [staged/web_demo]."""
import os
from pathlib import Path
import secrets
import sys
import tempfile
from unittest.mock import patch


CORE = ("grammar", "reading", "speaking", "writing", "listening", "vocabulary",
        "minigame_snake", "minigame_wordblast", "minigame_fillword", "minigame_crossword")


def check(b, hosted):
    b.init_db()
    with b.get_connection() as db:
        assert db.execute("PRAGMA database_list").fetchone()[2] == os.environ["ENGLISH_APP_DB_PATH"]
        db.executemany("INSERT INTO users (id,login_hash,password_hash) VALUES(?,?,'unusable')",
                       [(1, "test1"), (2, "test2")])

    def record(kind, uid=1, **kwargs):
        b.create_attempt(b.AttemptCreate(activity_type=kind, duration_seconds=7, **kwargs), user={"id": uid})

    def awards(uid=1):
        items = b.stats(user={"id": uid})["achievements"]
        result = {a["code"]: a for a in items}
        assert len(items) == len(result) == 30
        assert not {"first_mastered", "mastered_10", "mastered_50"} & result.keys()
        return result

    def progress(code, current, target):
        a = awards()[code]
        assert a["unlocked"] == (current >= target), a
        assert a["progress"] == {"current": min(current, target), "target": target}, a

    progress("all_rounder", 0, 5)
    progress("all_types_day", 0, 10)
    record("flashcards")
    assert b.stats(user={"id": 1})["activities"]["flashcards"]["total_seconds"] == 7
    for kind in CORE[:4]:
        record(kind)
    record("grammar")
    record(CORE[4], uid=2)
    progress("all_rounder", 4, 5)
    progress("all_types_day", 4, 10)
    record(CORE[4])
    progress("all_rounder", 5, 5)
    for kind in CORE[5:9]:
        record(kind)
    with b.get_connection() as db:
        db.execute("""INSERT INTO daily_stats(user_id,day,activity_type,attempts_count)
                      VALUES (1,'2020-01-01',?,1)""", (CORE[-1],))
        # Neither an unrelated legacy key nor another learner's activity can complete today's set.
        db.execute("""INSERT INTO daily_stats(user_id,day,activity_type,attempts_count)
                      SELECT 1,day,'unknown:xyz',1 FROM daily_stats
                      WHERE user_id=1 AND activity_type='grammar'""")
        if hosted:
            db.execute("""INSERT INTO daily_stats(user_id,day,activity_type,attempts_count)
                          SELECT 1,day,'lesson:105',1 FROM daily_stats
                          WHERE user_id=1 AND activity_type='grammar'""")
    record(CORE[-1], uid=2)
    progress("all_types_day", 9, 10)
    record(CORE[-1], observations=[{"item_type": "word", "key": "train", "display": "поезд", "is_correct": False}])
    progress("all_types_day", 10, 10)
    progress("all_rounder", 5, 5)
    unlocked = {code for code, a in awards().items() if a["unlocked"]}
    assert {"snake_first", "wordblast_first", "fillword_first", "crossword_first"} <= unlocked
    assert "totally_wrong" not in unlocked
    assert awards(2)["all_rounder"]["progress"]["current"] == 2
    with b.get_connection() as db:
        assert db.execute("SELECT status FROM goals WHERE user_id=1 AND item_key='train'").fetchone()[0] == "needs_review"
        db.execute("UPDATE users SET native_language='ru', learning_goal='travel', study_frequency='daily' WHERE id=1")
    progress("profile_complete", 1, 1)
    print("30 awards, 4 games, 4/5 and 9/10 boundaries, UTC days, review, separate profiles OK")


def check_cards():
    from app import app, current_user, vocabulary
    from fastapi.testclient import TestClient

    with TestClient(app, base_url="https://testserver") as client:
        try:
            app.dependency_overrides[current_user] = lambda: 2
            answer = dict(word="train", level=2, duration_seconds=17)
            with patch.object(vocabulary, "answer_card", side_effect=[{"saved": True}, {"saved": False}]):
                assert client.post("/api/cards/answer", json=answer).status_code == 200
                assert client.post("/api/cards/answer", json=answer).status_code == 409
            data = client.get("/api/v1/stats").json()
            cards = data["activities"]["flashcards"]
            assert cards["count"] == 1 and cards["total_seconds"] == 17 and cards["scored_count"] == 0
            assert len(data["achievements"]) == 30 and data["overall"]["count"] == 3
            rules = {a["code"]: a["progress"] for a in data["achievements"]}
            assert rules["all_rounder"] == {"current": 2, "target": 5}
            assert rules["all_types_day"] == {"current": 2, "target": 10}
            print("Card answer, rejected retry and Progress with 30 awards OK")
        finally:
            app.dependency_overrides.clear()


def main():
    if len(sys.argv) not in (2, 3) or not __debug__:
        raise SystemExit(__doc__)
    backend = Path(sys.argv[1]).resolve(strict=True)
    with tempfile.TemporaryDirectory() as work:
        db = str(Path(work).resolve() / "scratch.sqlite3")
        os.environ.update(MULTILINGO_ACCOUNT_MODE="1", MULTILINGO_DB_PATH=db, MULTILINGO_BACKEND_DIR=str(backend),
                          ENGLISH_APP_DB_PATH=db, JWT_SECRET_KEY=secrets.token_urlsafe(48),
                          MULTILINGO_LOGIN_KEY=secrets.token_urlsafe(48), PYTHON_DOTENV_DISABLED="1")
        if len(sys.argv) == 3:
            web = Path(sys.argv[2]).resolve(strict=True)
            sys.path.insert(0, str(web))
            from app import data
            check(data.backend, True)
            check_cards()
        else:
            sys.path.insert(0, str(backend))
            from app import main as b
            check(b, False)


if __name__ == "__main__":
    main()
