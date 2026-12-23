"""Проверка итогов «Змейки». Запуск из web_demo: python -m unittest test_snake_check."""
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app
from parts import games, snake_check

URL = "/api/games/snake"


class SnakeCheckTests(TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def issue(self, words=("a", "b", "c", "d", "e")):
        # Из стартовой точки (4, 6) до первой буквы ведут три шага r,u,u.
        cells = [(5, 4), (8, 4), (11, 4), (14, 4), (2, 1), (8, 8), (14, 11)]
        payload = {"source": "demo", "available": 0, "words": [
            {"word": word, "definition": "Clue", "bank": list(word + "xyz")} for word in words
        ]}
        with patch.object(games, "snake_round", return_value=payload), \
                patch.object(snake_check.random, "sample", side_effect=lambda _, n: cells[:n]):
            return self.client.get(URL + "?demo=true").json()["round_id"]

    def post(self, token, moves, **extra):
        return self.client.post(URL + "/check", json={"round_id": token, "moves": moves, **extra})

    def test_server_uses_egors_checker_and_computes_the_score(self):
        token = self.issue()
        with patch.object(games.start, "is_correct_letter", wraps=games.start.is_correct_letter) as checker:
            end = self.post(token, "ruu" * 5).json()
            self.assertEqual(end, {"status": "won", "score": 5, "reason": None})
            self.assertEqual([call.args[2] for call in checker.call_args_list], list("abcde"))
        with patch.object(games.start, "is_correct_letter", return_value=False):
            self.assertEqual(self.post(token, "ruu").json(),
                             {"status": "lost", "score": 0, "reason": "letter"})
        self.assertEqual(self.post(token, "ruu" * 5).json(), end)

    def test_endless_carries_server_score_and_retry_returns_same_board(self):
        token = self.issue()
        first = self.post(token, "ruu", endless=True)
        self.assertEqual(first.json(), {"status": "word", "reason": None, "score": 1})
        payload = {"source": "demo", "available": 0, "words": [
            {"word": word, "definition": "Clue", "bank": list(word + "xyz")} for word in "edcba"
        ]}
        with patch.object(games, "snake_round", return_value=payload) as following, \
                patch.object(snake_check.random, "sample", return_value=[(5, 4), (8, 4), (11, 4), (14, 4)]), \
                patch.object(games.start, "is_correct_letter", wraps=games.start.is_correct_letter) as checker:
            result = self.post(token, "ruu" * 5, endless=True).json()
            again = self.post(token, "ruu" * 5, endless=True).json()
            self.assertEqual(result, again)
            self.assertEqual(result["score"], 5)
            following.assert_called_once_with([], continuing=True)
            batch = result["next_round"]
            self.assertNotEqual(batch["words"][0]["word"], "e")
            new = batch["round_id"]
            self.assertNotEqual(token, new)
            second = self.post(new, "ruu", endless=True).json()
            self.assertEqual(second, {"status": "word", "reason": None, "score": 6})
            self.assertEqual(checker.call_args.args[2], batch["words"][0]["word"])
            self.assertEqual(self.post(new, "r" * 13, endless=True).json(),
                             {"status": "lost", "score": 5, "reason": "wall"})
            self.assertEqual(self.post(new, "ruu", endless=True, score=75).status_code, 422)
            with TestClient(app) as other:
                result = other.post(URL + "/check", json={"round_id": new, "moves": "ruu", "endless": True})
                self.assertEqual(result.status_code, 410)

    def test_endless_demo_stays_playable(self):
        token = self.issue()
        with patch("parts.vocabulary.get_words", side_effect=AssertionError("unexpected dictionary")):
            batch = self.post(token, "ruu" * 5, endless=True).json()["next_round"]
        self.assertEqual(batch["source"], "demo")
        self.assertEqual(len({word["word"] for word in batch["words"]}), 5)
        for word in batch["words"]:
            self.assertEqual(len(word["cells"]), len(word["word"]) + 3)

    def test_personal_dictionary_retried_only_at_end_of_batch(self):
        payload = {"source": "personal", "available": 5, "words": [
            {"word": w, "definition": "Clue", "bank": list(w + "xyz")} for w in "abcde"
        ]}
        with patch.object(snake_check.random, "sample", return_value=[(5, 4), (8, 4), (11, 4), (14, 4)]), \
                patch.object(games, "snake_round", return_value=payload):
            token = self.client.get(URL + "?demo=true").json()["round_id"]
        cards = [{"word": w, "translation": "Clue"} for w in ["rock", "sea", "tree", "sky", "lake"]]
        with patch("parts.vocabulary.get_words", side_effect=[RuntimeError(), {"cards": cards}]) as get:
            self.assertEqual(self.post(token, "ruu", endless=True).status_code, 200)
            get.assert_not_called()
            self.assertEqual(self.post(token, "ruu" * 5, endless=True).status_code, 503)
            batch = self.post(token, "ruu" * 5, endless=True).json()["next_round"]
            self.assertEqual(batch["source"], "personal")
            self.assertCountEqual([w["word"] for w in batch["words"]], [c["word"] for c in cards])

    def test_repeated_letters_and_collision(self):
        token = self.issue(("book", "b", "c", "d", "e"))
        self.assertEqual(self.post(token, "ruu" + "r" * 9).json(),
                         {"status": "word", "score": 4, "reason": None})
        self.assertEqual(self.post(token, "ruu" + "r" * 6 + "dlu").json(),
                         {"status": "lost", "score": 3, "reason": "self"})
        self.assertEqual(self.post(token, "ruu" + "r" * 9 + "r" * 13).json(),
                         {"status": "lost", "score": 4, "reason": "wall"})

    def test_wrong_apple(self):
        token = self.issue()
        # Первое слово закончено. Затем идём к (8, 4), где лежит x вместо b.
        self.assertEqual(self.post(token, "ruurrrruu").json(),
                         {"status": "lost", "score": 1, "reason": "letter"})

    def test_invalid_moves_or_extra_fields(self):
        token = self.issue()
        for moves in ("", "rx", "l", "rl", "ru", "r" * 14, "ruu" * 5 + "r", "r" * 6001):
            with self.subTest(moves=moves[:20]):
                self.assertEqual(self.post(token, moves).status_code, 422)
        for key in ("score", "user_id", "words", "status"):
            self.assertEqual(self.post(token, "ruu", **{key: 1}).status_code, 422)

    def test_another_owner_or_expired_round(self):
        with patch.object(snake_check, "monotonic", return_value=1):
            token = self.issue()
            with TestClient(app) as other:
                result = other.post(URL + "/check", json={"round_id": token, "moves": "ruu"})
                self.assertEqual(result.status_code, 410)
            self.assertEqual(self.post(token, "ruu").status_code, 200)
        with patch.object(snake_check, "monotonic", return_value=1 + snake_check.TTL):
            self.assertEqual(self.post(token, "ruu").status_code, 410)

    def test_real_round_geometry_and_wall(self):
        payload = self.client.get(URL + "?demo=true").json()
        for word in payload["words"]:
            cells = set(map(tuple, word["cells"]))
            self.assertTrue(cells <= set(snake_check.CELLS))
            self.assertEqual(len(cells), len(word["bank"]))
        result = self.post(payload["round_id"], "r" * 13)
        self.assertEqual(result.json(), {"status": "lost", "score": 0, "reason": "wall"})
