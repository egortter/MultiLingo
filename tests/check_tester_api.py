"""Проверка API без сети. Из корня проекта запусти python -B tests/check_tester_api.py."""
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient


TASKS = {
    1: dict(kind="exact", task_subtype="vocabulary", correct_answer="apple"),
    2: dict(kind="essay", task_subtype="writing", task_prompt="Describe your town. " * 20),
    3: dict(kind="digits", task_subtype="listening", correct_digits="483"),
    4: dict(kind="pairs", task_subtype="vocabulary",
            correct_pairs=[["book", "книга"], ["pen", "ручка"]]),
}


def check(client):
    def post(path, body, status):
        response = client.post("/api/v1/" + path, json=body)
        assert response.status_code == status, (path, response.status_code)
        return response.json()

    answer = {"user_answer": "pear"}
    post("check/exact/1", answer, 401)
    auth = post("auth/register", {"login": "student", "password": secrets.token_urlsafe(24)}, 201)
    client.headers["Authorization"] = "Bearer " + auth["access_token"]
    post("check/exact/99", answer, 404)
    post("check/exact/1", {**answer, "correct_answer": "pear"}, 422)
    post("check/exact/1", {**answer, "duration_seconds": True}, 422)
    post("check/listening/3", {"user_digits": "4x3"}, 422)
    post("check/pairs/1", {"user_pairs": []}, 409)
    assert client.get("/api/v1/attempts").json() == []

    ids = []
    for path, body, score, maximum, correct, hidden in (
        ("exact/1", answer, 0, 100, False, "apple"),
        ("essay/2", {"user_answer": "My town has a park."}, 75, 100, True, "Describe"),
        ("listening/3", {"user_digits": "481"}, 2, 3, False, "483"),
        ("pairs/4", {"user_pairs": [["pen", "ручка"], ["book", "книга"]]}, 2, 2, True, "книга"),
    ):
        result = post("check/" + path, {**body, "duration_seconds": 9}, 201)
        attempt = result["attempt"]
        for row in (result["check"], attempt):
            assert (row["score"], row["max_score"], row["duration_seconds"]) == (score, maximum, 9), path
        assert result["check"]["is_correct"] is correct, path
        observation, = attempt["observations"]
        assert hidden not in observation["display"], path
        ids.append(attempt["id"])
        assert [row["id"] for row in client.get("/api/v1/attempts").json()] == ids[::-1], path


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit(__doc__)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with TemporaryDirectory() as folder:
        os.environ.update(ENGLISH_APP_DB_PATH=str(Path(folder) / "test.sqlite3"),
                          JWT_SECRET_KEY=secrets.token_urlsafe(48), MULTILINGO_LOCAL_ONLY="1")
        from app import main

        reply = '{"grammar_score": 80, "meaning_score": 70, "errors": []}'
        with patch.dict(main.CHECK_TASKS, TASKS, clear=True), TestClient(main.app) as client:
            with patch.object(main.Tester, "_request_ai", return_value=reply) as ask:
                check(client)
                ask.assert_called_once()
    print("OK: exact, essay, listening, pairs")
