"""Run in the dictionary environment with the student's vocabulary modules installed.

python -I -B web_demo/check_words_storage.py
"""
from pathlib import Path
import os
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "web_demo"), str(ROOT / "vocabulary"), str(ROOT)]
import dictionary_service
import sqlite3
from contextlib import closing
from parts import word_store
import ai
import requests


def check():
    # Like the socket server, import the student's database code in a new child
    # per request, so module-level connection bindings can't leak across users.
    if not __debug__ or not hasattr(os, "fork"):
        raise RuntimeError("Run under Linux without -O")

    with tempfile.TemporaryDirectory() as state:
        site = Path(state) / "site.sqlite3"
        with closing(sqlite3.connect(site)) as db, db:
            db.execute("CREATE TABLE users (id INTEGER PRIMARY KEY)")
            db.executemany("INSERT INTO users VALUES (?)", [(1,), (2,)])
            word_store.initialize(db)

        def request(action, uid, run, expected_count, added=None):
            pid = os.fork()
            if pid:
                assert os.waitpid(pid, 0)[1] == 0
                return
            try:
                with tempfile.TemporaryDirectory() as temp, \
                        patch.object(ai, "get_everything", return_value={
                            "frequency": 60, "meaning": "Test", "translation": "Тест"}), \
                        patch.object(ai, "translate", return_value="Тест"), \
                        patch.object(ai, "get_meaning", return_value="Test"), \
                        patch.object(requests, "get") as external:
                    external.return_value.json.return_value = []
                    payload = dict(action=action, user=uid, run=run, text="london" if action == "add" else "")

                    def invoke(body):
                        return dictionary_service.handle(body, Path(temp))

                    data = word_store.dispatch(site, payload, invoke) if run == "account" else invoke(payload)
                    if action == "add":
                        assert data["added"] is added
                    else:
                        assert len(data["cards"]) == expected_count
            except Exception:
                import traceback
                traceback.print_exc()
                os._exit(1)
            os._exit(0)

        request("add", 1, "account", 1, True)
        request("list", 1, "a" * 24, 0)
        request("list", 2, "account", 0)
        request("add", 2, "account", 1, True)
        request("add", 1, "account", 1, False)
        for uid in (1, 2):
            request("list", uid, "account", 1)
        assert list(Path(state).iterdir()) == [site]
    print("OK: durable cards across processes, isolated guest and two accounts, duplicate ignored")


if __name__ == "__main__":
    check()
