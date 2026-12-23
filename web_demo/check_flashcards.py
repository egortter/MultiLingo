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


def request(accounts, uid, action, word="", level=None, *, calls=None, fail_related=False):
    # Each worker imports the student's modules only after the adapter binds its DB.
    with tempfile.TemporaryDirectory() as work:
        result = Path(work) / "response.json"
        pid = os.fork()
        if pid:
            assert os.waitpid(pid, 0)[1] == 0, (uid, action, word, level)
            return json.loads(result.read_text(encoding="utf-8"))
        try:
            with patch.object(ai, "get_everything", return_value={
                    "frequency": 60, "meaning": "Test", "translation": "Тест"}) as get_all, \
                    patch.object(ai, "get_meaning", return_value="Test"), \
                    patch.object(ai, "translate", return_value="Тест"), \
                    patch.object(ai, "get_sentence", return_value=f"I know {word}.\nЯ знаю это слово."), \
                    patch.object(requests.sessions.Session, "request", side_effect=AssertionError("Network")), \
                    patch.object(requests, "get") as external:
                external.return_value.json.return_value = []
                if fail_related:
                    external.side_effect = requests.Timeout("failed recommendation")
                data = word_store.dispatch(
                    accounts / "site.sqlite3",
                    dict(user=uid, action=action, text=word, level=level),
                    lambda payload: dictionary_service.handle(payload, Path(work)))
                if calls is not None:
                    assert get_all.call_count == calls, (action, get_all.call_count, calls)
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


def level_of(word):
    # Не импортируем main до привязки соединения в дочернем процессе.
    score = ai.get_frequency(word)
    return next(level for minimum, level in zip((78, 70, 62, 54, 42, 0), ("A1", "A2", "B1", "B2", "C1", "C2"))
                if score >= minimum)


def check():
    if not __debug__ or not hasattr(os, "fork"):
        raise RuntimeError("Run under Linux without -O")

    with tempfile.TemporaryDirectory() as state:
        accounts = Path(state)
        first, second = 101, 202
        with closing(sqlite3.connect(accounts / "site.sqlite3")) as db, db:
            db.execute("CREATE TABLE users (id INTEGER PRIMARY KEY)")
            db.executemany("INSERT INTO users VALUES (?)", [(first,), (second,)])
            db.execute("CREATE TABLE relatives (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, "
                       "word TEXT NOT NULL, frequency_rank INTEGER NOT NULL, UNIQUE(user_id,word))")
            db.execute("INSERT INTO relatives VALUES (1, ?, 'present', 5)", (second,))
            word_store.initialize(db)
            word_store.initialize(db)
        assert request(accounts, second, "list", calls=0)["relatives"][0]["word"] == "present"
        initial = request(accounts, first, "list", calls=0)
        assert initial["cards"] == []
        # У стартового apple сохранён старый rank=100. Уровень берём по слову.
        assert initial["relatives"][0]["level"] == level_of("apple")
        assert request(accounts, first, "remove", "Apple") == {"removed": True}
        assert request(accounts, first, "list") == {"cards": [], "relatives": []}
        assert request(accounts, first, "relative", "apple") == {"error": "missing"}
        assert request(accounts, first, "remove", "missing") == {"removed": False}
        words = ["time", "hand", "way", "day"]
        with closing(sqlite3.connect(accounts / "site.sqlite3")) as db, db:
            db.executemany("INSERT INTO relatives(user_id, word, frequency_rank) VALUES (?,?,?)",
                           [(first, word, 60) for word in words])
        assert len(set(words)) == 4
        assert all(isinstance(row["frequency_rank"], int) for row in initial["relatives"])
        shared = words[0]
        assert request(accounts, first, "details", "unlisted") == {"error": "missing"}
        assert request(accounts, first, "relative", "unlisted") == {"error": "missing"}
        assert_details(request(accounts, first, "details", shared, calls=1), shared)
        assert_details(request(accounts, first, "details", shared, calls=0), shared)
        assert request(accounts, first, "list")["cards"] == []

        for word in words:
            added = request(accounts, first, "relative", word, calls=0 if word == shared else 1)
            assert added["added"] is True
            assert_card(added["card"], word)
            assert added["card"]["level"] == level_of(word)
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
        added = request(accounts, first, "add", "listening", calls=1, fail_related=True)
        assert added["added"] is True
        assert_card(added["card"], "listening")
        assert request(accounts, first, "add", "listening", calls=0)["added"] is False
        assert len(request(accounts, first, "list", calls=0)["cards"]) == 5
        assert len(request(accounts, second, "list", calls=0)["cards"]) == 1
        # Отложенный ответ генератора не должен снова предложить скрытые слова.
        with closing(sqlite3.connect(accounts / "site.sqlite3")) as db, db:
            db.execute("INSERT INTO relatives(user_id,word,frequency_rank) VALUES (?,?,?)",
                       (first, "train station", 55))
        assert request(accounts, first, "remove", "train station")["removed"]
        assert request(accounts, first, "remove", shared.upper())["removed"]
        def delayed(payload):
            return {"_change": {"relatives": [(word, 99, "Test", "Тест")
                                              for word in ("APPLE", "Train Station", shared)]}}
        word_store.dispatch(accounts / "site.sqlite3", {"user": first, "action": "list"}, delayed)
        after = request(accounts, first, "list")
        assert after["relatives"] == [] and len(after["cards"]) == 4
        assert request(accounts, first, "cards")["total"] == 4
        assert request(accounts, first, "answer", shared, 4) == {"saved": False}
        assert request(accounts, first, "details", shared) == {"error": "missing"}
        assert request(accounts, second, "cards")["total"] == 1
        assert schedule(accounts, second, shared) == untouched
        assert request(accounts, first, "add", shared, calls=0)["added"]
        assert shared in {row["word"] for row in request(accounts, first, "cards")["cards"]}
        assert request(accounts, first, "add", "apple", calls=0)["card"]["level"] == level_of("apple")
        # Два старых написания одного слова и отклонённое предложение во время сохранения.
        with closing(sqlite3.connect(accounts / "site.sqlite3")) as db, db:
            db.executemany("INSERT INTO cards(user_id,word,meaning,translation,frequency_rank) VALUES (?,?,?,?,?)",
                           [(first, word, "Do not", "не надо", 50) for word in ("Don’t", "don't")])
            db.execute("INSERT INTO relatives(user_id,word,frequency_rank) VALUES (?,?,?)", (first, "later", 50))
        assert request(accounts, first, "remove", "don't")["removed"]
        assert request(accounts, first, "add", "don't", calls=0)["added"]
        assert request(accounts, first, "details", "don't", calls=0)["meaning"] == "Do not"

        def slow_save(payload):
            assert request(accounts, first, "remove", "later")["removed"]
            return {"added": True, "card": {"word": "later", "meaning": "Later", "translation": "позже"},
                    "_change": {"rank": 50}}

        result = word_store.dispatch(accounts / "site.sqlite3",
                                     {"user": first, "action": "relative", "text": "later"}, slow_save)
        assert result == {"error": "missing"}
        assert request(accounts, first, "details", "later") == {"error": "missing"}
        assert [p.name for p in accounts.iterdir()] == ["site.sqlite3"]
    print("OK: shared site.sqlite3, candidate details, durable cards, levels 1–4, review schedule, A1–C2, hide/restore and two accounts")


if __name__ == "__main__":
    check()
