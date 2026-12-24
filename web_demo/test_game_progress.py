"""Запись подтверждённых действий в статистику без самооценок и очков в точности."""
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app, data, sessions, vocabulary
from parts import checking, games, snake_check


class GameProgressTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.client.get("/api/me")
        self.uid = sessions[self.client.cookies["multilingo_demo"]]
        self.save = self.enterContext(patch.object(data, "save_activity"))

    def test_only_accepted_rating_counts(self):
        url = "/api/cards/answer"
        body = {"word": "train", "level": 3, "duration_seconds": 18}
        with patch.object(vocabulary, "answer_card", side_effect=[{"saved": True}, {"saved": False}]):
            self.assertEqual(self.client.post(url, json=dict(body, score=1)).status_code, 422)
            self.assertEqual(self.client.post(url, json=dict(body, duration_seconds=-1)).status_code, 422)
            self.assertEqual(self.client.post(url, json=body).status_code, 200)
            self.assertEqual(self.client.post(url, json=body).status_code, 409)
        self.save.assert_called_once_with(self.uid, "flashcards", 18)

    def test_snake_terminal_moves_are_counted_once(self):
        url = "/api/games/snake"
        token = self.client.get(url + "?demo=true").json()["round_id"]
        body = {"round_id": token, "moves": "r" * 13}
        self.assertEqual(self.client.post(url + "/check", json=dict(body, moves="r")).status_code, 422)
        self.save.assert_not_called()
        for _ in range(2):
            self.assertEqual(self.client.post(url + "/check", json=body).json()["status"], "lost")
        self.save.assert_called_once_with(self.uid, "minigame_snake", 4)

    def test_intermediate_word_does_not_duplicate_a_winning_batch(self):
        url = "/api/games/snake"
        # Змейка движется по прямой от x=4, каждая следующая буква через два шага.
        batch = {"source": "demo", "words": [{"word": w, "bank": [w]} for w in "abcde"]}
        with patch.object(snake_check.random, "sample", side_effect=[[(x, 6)] for x in range(6, 15, 2)]):
            token = snake_check.issue(self.uid, batch)["round_id"]
        for i in range(1, 5):
            body = {"round_id": token, "moves": "rr" * i}
            self.assertEqual(self.client.post(url + "/check", json=body).json()["status"], "word")
        self.save.assert_not_called()
        body = {"round_id": token, "moves": "rr" * 5}
        for _ in range(2):
            self.assertEqual(self.client.post(url + "/check", json=body).json()["status"], "won")
        self.save.assert_called_once_with(self.uid, "minigame_snake", 3)

    @patch.object(vocabulary, "get_words", return_value={"cards": []})
    def test_wordblast_owner_letters_expiry_and_retry(self, _words):
        url = "/api/games/wordblast"
        with patch.object(games, "monotonic", return_value=100):
            batch = self.client.get(url).json()
        self.save.assert_not_called()
        check = url + "/check"
        body = {"round_id": batch["round_id"], "duration_seconds": 60,
                "letters": "".join(row["letter"] for row in batch["words"])}
        with patch.object(games, "monotonic", return_value=120):
            with patch.object(checking, "exact", return_value=False) as grade:
                self.assertEqual(self.client.post(check, json=body).status_code, 422)
                grade.assert_called_once_with("wordblast", "vocabulary", body["letters"], body["letters"],
                                              normalizer=str)
            with TestClient(app) as other:
                self.assertEqual(other.post(check, json=body).status_code, 410)
            for value in ({"score": 5}, {"letters": "zzzzz"}, {"duration_seconds": 3601}, {"user_id": 1}):
                self.assertEqual(self.client.post(check, json={**body, **value}).status_code, 422)
            self.save.assert_not_called()
            for _ in range(2):
                self.assertEqual(self.client.post(check, json=body).status_code, 200)
        with patch.object(games, "monotonic", return_value=1900):
            self.assertEqual(self.client.post(check, json=body).status_code, 410)
        self.save.assert_called_once_with(self.uid, "minigame_wordblast", 20)
