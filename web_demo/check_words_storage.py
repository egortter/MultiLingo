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
import ai
import requests


def check():
    # Like the socket server, import the student's database code in a new child
    # per request, so module-level connection bindings can't leak across users.
    if not __debug__ or not hasattr(os, "fork"):
        raise RuntimeError("Run under Linux without -O")

    with tempfile.TemporaryDirectory() as state:
        accounts = Path(state)

        def request(action, uid, run, expected_count, added=None):
            pid = os.fork()
            if pid:
                assert os.waitpid(pid, 0)[1] == 0
                return
            try:
                with tempfile.TemporaryDirectory() as temp, \
                        patch.object(ai, "get_frequency", return_value=60), \
                        patch.object(ai, "translate", return_value="Тест"), \
                        patch.object(ai, "get_meaning", return_value="Test"), \
                        patch.object(requests, "get") as external:
                    external.return_value.json.return_value = []
                    data = dictionary_service.handle(
                        dict(action=action, user=uid, run=run, text="london" if action == "add" else ""),
                        Path(temp), accounts)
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
        assert sorted(p.name for p in accounts.iterdir()) == ["account-1.sqlite3", "account-2.sqlite3"]
    print("OK: durable cards across processes, isolated guest and two accounts, duplicate ignored")


if __name__ == "__main__":
    check()
