"""Offline integration check. Run python -I -B web_demo/check_flashcards.py on Linux."""
from contextlib import closing
from datetime import datetime, timedelta
import json
from math import isclose
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import traceback
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "web_demo"), str(ROOT / "vocabulary"), str(ROOT)]
import dictionary_service
from parts import word_store
import ai
import requests


def request(accounts, uid, action, word="", level=None):
    # Each worker imports the student's modules only after the adapter binds its DB.
    with tempfile.TemporaryDirectory() as work:
        result = Path(work) / "response.json"
        pid = os.fork()
        if pid:
            assert os.waitpid(pid, 0)[1] == 0, (uid, action, word, level)
            return json.loads(result.read_text(encoding="utf-8"))
        try:
            with patch.object(ai, "get_frequency", return_value=60), \
                    patch.object(ai, "get_meaning", return_value="Test"), \
                    patch.object(ai, "translate", return_value="Тест"), \
                    patch.object(ai, "get_sentence", return_value=f"I know {word}.\nЯ знаю это слово."), \
                    patch.object(requests.sessions.Session, "request", side_effect=AssertionError("Network")), \
                    patch.object(requests, "get") as external:
                external.return_value.json.return_value = []
                data = word_store.dispatch(
                    accounts / "site.sqlite3",
                    dict(user=uid, action=action, text=word, level=level),
                    lambda payload: dictionary_service.handle(payload, Path(work)))
                assert "_change" not in data
                result.write_text(json.dumps(data), encoding="utf-8")
        except Exception:
            traceback.print_exc()
            os._exit(1)
        os._exit(0)


def assert_card(card, word):
    assert (card["word"], card["meaning"], card["translation"]) == (word, "Test", "Тест")


def assert_details(details, word):
    assert_card(details, word)
    assert details["example"]["en"] == f"I know {word}."
    assert details["example"]["ru"] == "Я знаю это слово."


def schedule(accounts, uid, word):
    path = accounts / "site.sqlite3"
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute(
            "SELECT easy_factor, repetitions, interval, reviewed_at, next_due_at "
            "FROM cards WHERE user_id = ? AND word = ?", (uid, word)).fetchall()
    assert len(rows) == 1
    return rows[0]


def check():
    if not __debug__ or not hasattr(os, "fork"):
        raise RuntimeError("Run under Linux without -O")

    with tempfile.TemporaryDirectory() as state:
        accounts = Path(state)
        first, second = 101, 202
        with closing(sqlite3.connect(accounts / "site.sqlite3")) as db, db:
            db.execute("CREATE TABLE users (id INTEGER PRIMARY KEY)")
            db.executemany("INSERT INTO users VALUES (?)", [(first,), (second,)])
            word_store.initialize(db)
        initial = request(accounts, first, "list")
        assert initial["cards"] == []
        words = [row["word"] for row in initial["relatives"][:4]]
        assert len(set(words)) == 4
        assert all(isinstance(row["frequency_rank"], int) for row in initial["relatives"])
        shared = words[0]
        assert request(accounts, first, "details", "unlisted") == {"error": "missing"}
        assert request(accounts, first, "relative", "unlisted") == {"error": "missing"}
        assert_details(request(accounts, first, "details", shared), shared)
        assert request(accounts, first, "list")["cards"] == []

        for word in words:
            added = request(accounts, first, "relative", word)
            assert added["added"] is True
            assert_card(added["card"], word)
        assert request(accounts, first, "add", shared)["added"] is False
        assert_details(request(accounts, first, "details", shared), shared)
        listing = request(accounts, first, "list")
        assert sorted(row["word"] for row in listing["cards"]) == sorted(words)
        assert not set(words).intersection(row["word"] for row in listing["relatives"])
        due = request(accounts, first, "cards")
        assert due["total"] == 4
        assert sorted(row["word"] for row in due["cards"]) == sorted(words)
        for card in due["cards"]:
            assert_card(card, card["word"])

        assert request(accounts, second, "cards")["cards"] == []
        assert request(accounts, second, "answer", shared, 4)["saved"] is False
        assert request(accounts, second, "add", shared)["added"] is True
        untouched = schedule(accounts, second, shared)

        for level, word in enumerate(words, 1):
            assert request(accounts, first, "answer", word, level)["saved"] is True
            saved = schedule(accounts, first, word)
            factor, repetitions, interval, reviewed, due_at = saved
            assert isclose(factor, (2.18, 2.36, 2.5, 2.6)[level - 1])
            assert repetitions == (0 if level == 1 else 1)
            assert interval == 1
            assert datetime.fromisoformat(due_at) - datetime.fromisoformat(reviewed) == timedelta(days=1)
            assert request(accounts, first, "answer", word, 4)["saved"] is False
            assert schedule(accounts, first, word) == saved

        assert request(accounts, first, "cards")["cards"] == []
        assert len(request(accounts, first, "list")["cards"]) == 4
        assert schedule(accounts, second, shared) == untouched
        assert [row["word"] for row in request(accounts, second, "cards")["cards"]] == [shared]

        # Advance only one test card to its next review without waiting a day.
        with closing(sqlite3.connect(accounts / "site.sqlite3")) as db, db:
            db.execute("UPDATE cards SET next_due_at = ? WHERE user_id = ? AND word = ?",
                       ("2001-01-01T00:00:00", first, shared))
        assert [row["word"] for row in request(accounts, first, "cards")["cards"]] == [shared]
        assert [p.name for p in accounts.iterdir()] == ["site.sqlite3"]
    print("OK: shared site.sqlite3, candidate details, durable cards, levels 1–4, review schedule, duplicates and two accounts")


if __name__ == "__main__":
    check()
