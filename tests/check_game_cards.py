"""Проверка игровых карточек с настоящим API аккаунтов и временной SQLite."""
import os
from pathlib import Path
from secrets import token_urlsafe
import socket
import sqlite3
import sys
import tempfile
from unittest.mock import patch


def main(site, backend, folder):
    db_path = str(folder / "check.sqlite3")
    os.environ.update(MULTILINGO_LOCAL_ONLY="1", MULTILINGO_ACCOUNT_MODE="1",
                      MULTILINGO_BACKEND_DIR=str(backend), MULTILINGO_DB_PATH=db_path,
                      ENGLISH_APP_DB_PATH=db_path, MULTILINGO_LOGIN_KEY=token_urlsafe(36),
                      JWT_SECRET_KEY=token_urlsafe(36), PYTHON_DOTENV_DISABLED="1")
    os.environ.pop("MULTILINGO_WORDS_SOCKET", None)
    sys.path.insert(0, str(site))
    import accounts
    from parts import games, word_store

    data = accounts.initialize(accounts.load_backend())
    connect = data.backend.get_connection
    words = ("cat", "dog", "sun", "fly", "red")

    def snapshot():
        tables = ("cards", "attempts", "observations", "goals", "daily_stats", "user_streaks")
        with connect() as db:
            return {table: [tuple(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY rowid")]
                    for table in tables}

    def factors(uid):
        with connect() as db:
            return {word: round(ef, 8) for word, ef in db.execute(
                "SELECT word, easy_factor FROM cards WHERE user_id=?", (uid,))}

    with connect() as db:
        assert db.execute("PRAGMA database_list").fetchone()[2] == db_path
        db.executemany("INSERT INTO users (id,login_hash,password_hash) VALUES(?,?,'unusable')",
                       [(1, "test1"), (2, "test2")])
        db.executemany("""INSERT INTO cards(user_id,word,translation,frequency_rank)
                          VALUES(?,?,'перевод',50)""", [(uid, w) for uid in (1, 2) for w in words])
        cards = [dict(row) for row in db.execute("SELECT * FROM cards WHERE user_id=1")]

    batch = games.issue_wordblast(1, cards, 1)
    assert batch["source"] == "personal"
    missed, right, other, hidden, removed = [item["en"] for item in batch["words"]]
    letters = "".join(item["letter"] for item in batch["words"])
    first = next(ch for ch in letters if ch != letters[0]) + letters[1:]

    def finish():
        return games.finish_wordblast(1, batch["round_id"], letters, 5, data.save_activity,
                                      first_letters=first)

    # Состав словаря мог измениться между выдачей набора и завершением раунда.
    with connect() as db:
        assert word_store.delete_cards_api(db, 1, hidden)["removed"]
        db.execute("DELETE FROM cards WHERE user_id=1 AND word=?", (removed,))
        db.execute("""CREATE TRIGGER broken_review AFTER UPDATE OF easy_factor ON cards
                      WHEN (SELECT COUNT(*) FROM cards WHERE user_id=1 AND easy_factor<1e9
                            AND easy_factor<>2.5) >= 2
                      BEGIN SELECT RAISE(ABORT, 'card write failed'); END""")
    before = snapshot()
    try:
        finish()
    except sqlite3.IntegrityError as exc:
        assert "card write failed" in str(exc)
    else:
        raise AssertionError("Expected the second card update to fail")
    assert snapshot() == before
    with connect() as db:
        db.execute("DROP TRIGGER broken_review")

    # Неуспешную запись можно повторить. После успеха тот же round_id ничего не меняет.
    assert finish()
    saved = snapshot()
    assert finish()
    assert snapshot() == saved
    assert len(saved["attempts"]) == len(saved["observations"]) == len(saved["goals"]) == 1
    assert factors(1) == {missed: 2.18, right: 2.6, other: 2.6, hidden: 1e9}
    with connect() as db:
        assert tuple(db.execute("SELECT item_key,is_correct FROM observations").fetchone()) == (missed, 0)

    attempt = data.save_activity(1, "minigame_snake", 3, correct_words=(missed,), observations=[
        dict(item_type="word", key=right, display="перевод", is_correct=False)])
    assert factors(1) == {missed: 2.28, right: 2.28, other: 2.6, hidden: 1e9}
    assert factors(2) == dict.fromkeys(words, 2.5)
    with connect() as db:
        rows = db.execute("SELECT item_key,is_correct FROM observations WHERE attempt_id=?", (attempt,))
        assert [tuple(row) for row in rows] == [(right, 0)]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    print("OK: Word Blast, Snake, per-word results, isolation, hidden and removed cards, retry and rollback")


if __name__ == "__main__":
    if len(sys.argv) != 3 or not __debug__:
        raise SystemExit("Pass web_demo and backend directories without -O")
    with tempfile.TemporaryDirectory() as temp, patch.object(
            socket.socket, "connect", side_effect=AssertionError("Unexpected network or socket access")):
        main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(temp).resolve())
