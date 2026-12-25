"""Проверка Personal lesson и словаря. Запускать отдельным процессом с путями web_demo и backend."""
import json
import os
from pathlib import Path
from secrets import token_urlsafe
import socket
import sys
import tempfile
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient


def main(site, backend, folder):
    db_path = str(folder / "check.sqlite3")
    os.environ.update(MULTILINGO_LOCAL_ONLY="1", MULTILINGO_ACCOUNT_MODE="1",
                      MULTILINGO_BACKEND_DIR=str(backend), MULTILINGO_DB_PATH=db_path,
                      ENGLISH_APP_DB_PATH=db_path, MULTILINGO_LOGIN_KEY=token_urlsafe(36),
                      JWT_SECRET_KEY=token_urlsafe(36), PYTHON_DOTENV_DISABLED="1")
    os.environ.pop("MULTILINGO_WORDS_SOCKET", None)
    sys.path.insert(0, str(site))
    import accounts
    from parts import games, lesson_tasks, personal_lessons, practice_cards, vocabulary, word_store

    app = FastAPI()
    _, data = accounts.configured_accounts(app, None, None)
    connect = data.backend.get_connection
    sample = json.loads((site / "parts/sample_lesson.json").read_text(encoding="utf-8"))
    lesson = lesson_tasks.normalize(sample)
    auth = "/api/auth/"
    owner = {"login": "test1", "password": token_urlsafe(24)}

    def snapshot():
        tables = ("cards", "attempts", "lesson_attempts", "observations", "goals", "daily_stats", "user_streaks")
        with connect() as db:
            return {name: [tuple(row) for row in db.execute(f"SELECT * FROM {name} ORDER BY rowid")]
                    for name in tables}

    def factors(user_id):
        with connect() as db:
            return {word: round(ef, 8) for word, ef in db.execute(
                "SELECT word, easy_factor FROM cards WHERE user_id=?", (user_id,))}

    def submit(exercise, answer, expected):
        result = client.post(path + "/attempts", json={"exercise_id": exercise, "answer": answer})
        assert result.status_code == 200, (exercise, result.status_code, result.text)
        assert result.json()["correct"] is expected
        return result.json()

    with patch("parts.vocabulary._invoke", side_effect=AssertionError("Unexpected dictionary call")), \
            TestClient(app, base_url="https://testserver", raise_server_exceptions=False) as client:
        assert client.post(auth + "register", json=owner).status_code == 201
        with connect() as db:
            assert db.execute("PRAGMA database_list").fetchone()[2] == db_path
            uid, = db.execute("SELECT id FROM users").fetchone()
            lid = db.execute("""INSERT INTO personal_lessons(user_id,source,status)
                                VALUES (?,'generated','building')""", (uid,)).lastrowid
            personal_lessons.save_lesson(db, lid, uid, lesson)
        path = f"/api/my-lessons/{lid}"
        assert client.get(path).status_code == 200
        assert client.post(path + "/start").status_code == 200
        before = snapshot()
        assert not before["cards"] and not before["attempts"]
        assert client.post(path + "/attempts", json={"exercise_id": 1, "answer": "z"}).status_code == 422
        assert snapshot() == before

        assert client.post(auth + "logout").status_code == 204
        assert client.post(auth + "register", json=dict(owner, login="test2")).status_code == 201
        assert client.post(path + "/attempts", json={"exercise_id": 1, "answer": "b"}).status_code == 404
        assert snapshot() == before
        with connect() as db:
            other, = db.execute("SELECT id FROM users WHERE id<>?", (uid,)).fetchone()
            db.execute("INSERT INTO cards(user_id,word,frequency_rank) VALUES (?,'level',50)", (other,))
        assert client.post(auth + "logout").status_code == 204
        assert client.post(auth + "login", json=owner).status_code == 200

        submit(1, "c", False)
        assert factors(uid) == {"level": 2.18}
        with connect() as db:
            db.execute("UPDATE cards SET meaning='-' WHERE user_id=? AND word='level'", (uid,))
        with patch.object(practice_cards, "review", wraps=practice_cards.review) as review:
            submit(1, "b", True)
            assert review.call_count == 1
        assert factors(uid) == {"level": 2.28}
        # Подготовленная рекомендация становится карточкой с переводом именно из урока.
        with connect() as db:
            db.execute("""INSERT INTO relatives(user_id,word,meaning,translation,frequency_rank)
                          VALUES (?,'Carrot','An orange vegetable','другой перевод',44)""", (uid,))
        submit(2, "b", True)
        assert factors(uid) == {"level": 2.28, "carrot": 2.6}
        with connect() as db:
            assert dict(db.execute("SELECT word, translation FROM cards WHERE user_id=?", (uid,))) == {
                "level": "уровень", "carrot": "морковь"}
            assert db.execute("SELECT count(*) FROM relatives WHERE user_id=?", (uid,)).fetchone()[0] == 0
            assert tuple(db.execute("SELECT meaning,frequency_rank FROM cards WHERE word='carrot'").fetchone()) == (
                "An orange vegetable", 44)
        with patch.object(vocabulary, "_invoke", side_effect=vocabulary.Unavailable):
            practice_cards.complete_definitions(connect, uid, ["level"])
        details = {"_change": {"definition": ["A stage in a game", "другой перевод", 65]}}
        with patch.object(vocabulary, "_invoke", return_value=details) as lookup:
            practice_cards.complete_definitions(connect, uid, ["level"])
            assert lookup.call_args.args[0]["cards"] == []
        with connect() as db:
            assert tuple(db.execute("""SELECT meaning,translation,frequency_rank FROM cards
                                       WHERE word='level' AND user_id=?""", (uid,)).fetchone()) == (
                "A stage in a game", "уровень", 65)
        assert factors(uid)["level"] == 2.28

        # Сбой на последней паре должен отменить и предыдущие изменения, включая статистику.
        pairs = ["e", "b", "c", "a", "d"]
        before = snapshot()
        with connect() as db:
            db.execute("""CREATE TRIGGER broken_card BEFORE INSERT ON cards WHEN NEW.word='character'
                          BEGIN SELECT RAISE(ABORT, 'card write failed'); END""")
        failed = client.post(path + "/attempts", json={"exercise_id": 3, "answer": pairs})
        assert failed.status_code in (500, 503), failed.status_code
        assert snapshot() == before
        with connect() as db:
            db.execute("DROP TRIGGER broken_card")

        assert "3 of 5" in submit(3, pairs, False)["feedback"]
        assert factors(uid) == {"level": 1.96, "game": 2.18, "score": 2.6,
                                "play": 2.6, "character": 2.6, "carrot": 2.6}
        cards = snapshot()["cards"]
        submit(5, "c", True)
        assert snapshot()["cards"] == cards

        # Никаких ручных сохранений. Карточек этого урока уже хватает для личного раунда.
        with connect() as db:
            deck = [dict(row) for row in db.execute("SELECT * FROM cards WHERE user_id=?", (uid,))]
        before = factors(uid)
        batch = games.issue_wordblast(uid, deck, 1)
        assert batch["source"] == "personal" and batch["available"] == len(before)
        letters = "".join(entry["letter"] for entry in batch["words"])
        assert games.finish_wordblast(uid, batch["round_id"], letters, 5, data.save_activity,
                                      first_letters=letters)
        for word in {entry["en"] for entry in batch["words"]}:
            before[word] = round(before[word] + 0.1, 2)
        assert factors(uid) == before

        with connect() as db:
            assert word_store.delete_cards_api(db, uid, "level")["removed"]
        before = snapshot()
        assert factors(uid)["level"] >= 1e9
        assert client.post(path + "/attempts", json={"exercise_id": 1, "answer": "b"}).status_code == 404
        assert snapshot() == before
        assert factors(other) == {"level": 2.5}
        with connect() as db:
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
            assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        print("OK: lesson cards, correction, partial matching, grammar, hidden words, isolation and rollback")


if __name__ == "__main__":
    if len(sys.argv) != 3 or not __debug__:
        raise SystemExit("Pass web_demo and backend directories without -O")
    with tempfile.TemporaryDirectory() as temp, patch.object(
            socket.socket, "connect", side_effect=AssertionError("Unexpected network or socket access")):
        main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(temp).resolve())
