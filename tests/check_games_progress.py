"""Run with the web_demo directory and the matching accounts backend. Only temporary SQLite."""
import os
from pathlib import Path
import secrets
import sys
import tempfile
from unittest.mock import patch

from fastapi.testclient import TestClient


def main():
    if len(sys.argv) != 3 or not __debug__:
        raise SystemExit("Pass web_demo and backend directories without -O")
    web, backend = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    sys.path.insert(0, str(web))
    with tempfile.TemporaryDirectory() as tmp:
        dbpath = str(Path(tmp).resolve() / "scratch.sqlite3")
        os.environ.update(MULTILINGO_ACCOUNT_MODE="1", MULTILINGO_DB_PATH=dbpath,
                          MULTILINGO_BACKEND_DIR=str(backend), ENGLISH_APP_DB_PATH=dbpath,
                          JWT_SECRET_KEY=secrets.token_urlsafe(48), MULTILINGO_LOGIN_KEY=secrets.token_urlsafe(48))
        from app import app, current_user, data, vocabulary
        from parts import games, snake_check
        from parts.travel_words import WORDS
        b = data.backend
        with b.get_connection() as db:
            assert db.execute("PRAGMA database_list").fetchone()[2] == dbpath
            db.executemany("INSERT INTO users (id,login_hash,password_hash) VALUES(?,?,'unusable')",
                           [(1, "test1"), (2, "test2")])
        data.save_activity(2, "flashcards", 3)
        cards = [{"word": k, "meaning": m, "translation": tr} for k, (tr, m, _) in WORDS.items()]
        game = "/api/games/"
        with TestClient(app, base_url="https://testserver") as client, \
                patch.object(vocabulary, "get_words", return_value={"cards": cards}), \
                patch.object(vocabulary, "hidden_words", return_value=set()):
            for name in ("crossword", "fillword", "snake", "wordblast"):
                assert client.post(game + name + "/check", json={}).status_code == 401
            app.dependency_overrides[current_user] = lambda: 1

            def submit(name, body):
                for _ in range(2):
                    res = client.post(game + name + "/check", json=body)
                    assert res.status_code == 200, (name, res.text[:250])

            # Deterministic personal round. Wrong apple two steps to the right.
            def snake_token():
                payload = {"source": "personal", "words": [
                    {"word": "train", "definition": "поезд", "bank": list("xtrain")}]}
                with patch.object(snake_check.random, "sample", return_value=[
                        (6, 6), (2, 1), (5, 1), (8, 1), (11, 1), (14, 1)]):
                    return snake_check.issue(1, payload)["round_id"]
            submit("snake", dict(round_id=snake_token(), moves="rr"))
            submit("snake", dict(round_id=snake_token(), moves="u" * 7))
            expected = {"minigame_snake": "train"}
            batch = {"source": "personal", "words": [
                {"en": x["word"], "ru": x["translation"], "letter": x["word"][0], "idx": 0}
                for x in cards[:5]]}
            with patch.object(games, "wordblast_round", return_value=batch):
                token = games.issue_wordblast(1, [], 1)["round_id"]
            letters = "".join(w["letter"] for w in batch["words"])
            first = next(ch for ch in letters if ch != letters[0]) + letters[1:]
            submit("wordblast", dict(round_id=token, letters=letters, first_letters=first, duration_seconds=10))
            expected["minigame_wordblast"] = cards[0]["word"]
            puzzle = client.get(game + "crossword").json()
            assert puzzle["source"] == "personal"
            answers = [w["word"] for w in puzzle["words"]]
            index = next(i for i, word in enumerate(answers) if word not in expected.values())
            misses = [None] * len(answers)
            misses[index] = dict(index=0, letter="a" if answers[index][0] != "a" else "b")
            submit("crossword", dict(round_id=puzzle["round_id"], answers=answers, first_answers=misses,
                                     duration_seconds=7))
            expected["minigame_crossword"] = answers[index]
            grid = dict(rows=["TRAINXXX"] + ["XXXXXXXX"] * 7,
                        words=[dict(row=0, col=0, direction="across", length=5)])
            r = client.post(game + "fillword", json=grid)
            assert r.status_code == 200, r.text
            submit("fillword", dict(round_id=r.json()["round_id"], paths=[[0, 4]], duration_seconds=3))
            with b.get_connection() as db:
                rows = db.execute("""SELECT a.activity_type, o.item_key, o.is_correct FROM observations o
                    JOIN attempts a ON a.id=o.attempt_id AND o.user_id=a.user_id
                    WHERE a.user_id=1 AND o.item_type='word'""").fetchall()
                assert len(rows) == 3 and {r[0]:r[1] for r in rows if not r[2]} == expected
                goals = db.execute("""SELECT item_key FROM goals WHERE user_id=1 AND status='needs_review'
                    AND wrong_count=1 AND next_review_at IS NOT NULL""").fetchall()
                assert {r[0] for r in goals} == set(expected.values())
                assert db.execute("SELECT COUNT(*) FROM goals WHERE user_id=2").fetchone()[0] == 0
                assert db.execute("SELECT COUNT(*) FROM attempts WHERE user_id=1").fetchone()[0] == 5
                assert db.execute("SELECT SUM(score_max_count) FROM daily_stats WHERE user_id=1").fetchone()[0] == 0
                if (web / "parts/lesson_generation.py").is_file():
                    from parts import lesson_generation
                    db.execute("UPDATE goals SET next_review_at='2020-01-01' WHERE user_id=1")
                    snapshot = lesson_generation.snapshot(db, 1, hidden=set())
                    assert {r[0] for r in snapshot.execute("SELECT item_key FROM goals")} == set(expected.values())
                    snapshot.close()
            stats = b.stats(user={"id": 1})
            assert b.stats(user={"id": 2})["activities"]["flashcards"]["count"] == 1
            unlocked = {a["code"] for a in stats["achievements"] if a["unlocked"]}
            assert {"snake_first", "wordblast_first", "crossword_first", "fillword_first"} <= unlocked
            assert not {"totally_wrong", "perfect_attempt"} & unlocked
            assert stats["activities"]["minigame_snake"]["count"] == 2
            assert len(stats["activities"]) == 4 and stats["current_streak_days"] == 1
            assert all(row["total_seconds"] > 0 for row in stats["activities"].values())
            daily = next(a for a in stats["achievements"] if a["code"] == "all_types_day")
            # Hosted daily achievement predates the two puzzle types. Main predates flashcards.
            assert daily["progress"]["target"] == (9 if (web / "parts/textbook_progress.py").is_file() else 10)
            if (web / "parts/textbook_progress.py").is_file():
                report = client.get("/api/v1/stats").json()
                assert report["overall"]["count"] == 5 and report["overall"]["avg_score_percent"] is None
                assert all(report["sources"][name]["overall"]["count"] == 0 for name in ("personal", "textbook"))
                assert report["activity_labels"]["minigame_fillword"] == "Fillword"
                for kind, word in expected.items():
                    assert report["activities"][kind]["recent_mistakes"] == [word]
                app.dependency_overrides[current_user] = lambda: 2
                assert set(client.get("/api/v1/stats").json()["activities"]) == {"flashcards"}
            print("4 games, 5 attempts, 3 review goals, 4 first awards, 2 isolated profiles OK")
            app.dependency_overrides.clear()


if __name__ == "__main__":
    main()
