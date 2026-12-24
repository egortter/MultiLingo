"""Проверка итогов «Змейки». Запуск из web_demo: python -m unittest test_snake_check."""
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app
from parts import checking, games, snake_check

URL = "/api/games/snake"
# Пять слов по одной букве с непрерывным движением от (4, 6) до (14, 1).
ROUTE = "ruu" + "uuu" + "rrr" * 3


def positions():
    return [
        [(5, 4), (8, 4), (11, 4), (14, 4), (2, 1), (8, 8), (14, 11)],
        [(5, 1), (8, 4), (5, 4), (5, 5)],  # Последние две позиции займёт тело.
        [(8, 1), (8, 4), (11, 4), (14, 4)],
        [(11, 1), (8, 4), (11, 4), (14, 4)],
        [(14, 1), (8, 4), (11, 4), (14, 4)],
    ]


class SnakeCheckTests(TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def issue(self, words=("a", "b", "c", "d", "e")):
        # Из стартовой точки (4, 6) до первой буквы ведут три шага r,u,u.
        cells = iter(positions())
        payload = {"source": "demo", "available": 0, "words": [
            {"word": word, "definition": "Clue", "bank": list(word + "xyz")} for word in words
        ]}
        with patch.object(games, "snake_round", return_value=payload), \
                patch.object(snake_check.random, "sample", side_effect=lambda _, n: next(cells)[:n]):
            return self.client.get(URL + "?demo=true").json()["round_id"]

    def post(self, token, moves, **extra):
        return self.client.post(URL + "/check", json={"round_id": token, "moves": moves, **extra})

    def test_server_uses_egors_checker_and_computes_the_score(self):
        token = self.issue()
        with patch.object(games.start, "is_correct_letter", wraps=games.start.is_correct_letter) as checker:
            end = self.post(token, ROUTE).json()
            self.assertEqual(end, {"status": "won", "score": 5, "reason": None})
            self.assertEqual([call.args[2] for call in checker.call_args_list], list("abcde"))
        with patch.object(games.start, "is_correct_letter", return_value=False):
            self.assertEqual(self.post(token, "ruu").json(),
                             {"status": "lost", "score": 0, "reason": "letter"})
        self.assertEqual(self.post(token, ROUTE).json(), end)

    def test_tester_can_reject_a_collected_word_before_credit(self):
        token = self.issue()
        with patch.object(checking, "exact", return_value=False) as grade:
            self.assertEqual(self.post(token, "ruu").json(),
                             {"status": "lost", "score": 0, "reason": "letter"})
        grade.assert_called_once_with("snake:0", "vocabulary", "a", "a", normalizer=str.lower)

    def test_endless_carries_server_score_and_retry_returns_same_board(self):
        token = self.issue()
        first = self.post(token, "ruu", endless=True)
        self.assertEqual(first.json()["score"], 1)
        self.assertEqual(first.json()["status"], "word")
        cells = first.json()["next_cells"]
        self.assertEqual(cells[:2], [[5, 1], [8, 4]])
        self.assertEqual(len(set(map(tuple, cells))), 4)
        self.assertTrue(set(map(tuple, cells)).isdisjoint({(5, 4), (5, 5), (5, 6), (4, 6)}))
        payload = {"source": "demo", "available": 0, "words": [
            {"word": word, "definition": "Clue", "bank": list(word + "xyz")} for word in "edcba"
        ]}
        with patch.object(games, "snake_round", return_value=payload) as following, \
                patch.object(snake_check.random, "sample", return_value=[(14, 4), (8, 1), (14, 1), (14, 2)]), \
                patch.object(games.start, "is_correct_letter", wraps=games.start.is_correct_letter) as checker:
            result = self.post(token, ROUTE, endless=True).json()
            again = self.post(token, ROUTE, endless=True).json()
            self.assertEqual(result, again)
            self.assertEqual(result["score"], 5)
            following.assert_called_once_with([], continuing=True, hidden=set())
            batch = result["next_round"]
            self.assertNotEqual(batch["words"][0]["word"], "e")
            new = batch["round_id"]
            self.assertNotEqual(token, new)
            cells = set(map(tuple, batch["words"][0]["cells"]))
            self.assertEqual(len(cells), 4)
            self.assertTrue(cells.isdisjoint({(i, 1) for i in range(7, 15)} | {(14, 2)}))
            second = self.post(new, "ddd", endless=True).json()
            self.assertEqual((second["status"], second["score"]), ("word", 6))
            self.assertEqual(checker.call_args.args[2], batch["words"][0]["word"])
            self.assertEqual(self.post(new, "l").status_code, 422)
            self.assertEqual(self.post(new, "dllu").json(),
                             {"status": "lost", "score": 5, "reason": "self"})
            self.assertEqual(self.post(token, ROUTE[:-3] + "drrru", endless=True).status_code, 422)
            self.assertEqual(self.post(new, "rrr", endless=True).json(),
                             {"status": "lost", "score": 5, "reason": "wall"})
            self.assertEqual(self.post(new, "ruu", endless=True, score=75).status_code, 422)
            with TestClient(app) as other:
                result = other.post(URL + "/check", json={"round_id": new, "moves": "ruu", "endless": True})
                self.assertEqual(result.status_code, 410)

    def test_endless_demo_stays_playable(self):
        token = self.issue()
        with patch("parts.vocabulary.get_words", side_effect=AssertionError("unexpected dictionary")):
            batch = self.post(token, ROUTE, endless=True).json()["next_round"]
        self.assertEqual(batch["source"], "demo")
        self.assertEqual(len({word["word"] for word in batch["words"]}), 5)
        for word in batch["words"]:
            self.assertEqual(len(word["cells"]), len(word["word"]) + 3)

    def test_personal_dictionary_retried_only_at_end_of_batch(self):
        payload = {"source": "personal", "available": 5, "words": [
            {"word": w, "definition": "Clue", "bank": list(w + "xyz")} for w in "abcde"
        ]}
        with patch.object(snake_check.random, "sample", side_effect=[row[:4] for row in positions()]), \
                patch.object(games, "snake_round", return_value=payload):
            token = self.client.get(URL + "?demo=true").json()["round_id"]
        cards = [{"word": w, "translation": "Clue"} for w in ["rock", "sea", "tree", "sky", "lake"]]
        with patch("parts.vocabulary.get_words", side_effect=[RuntimeError(), {"cards": cards}]) as get:
            self.assertEqual(self.post(token, "ruu", endless=True).status_code, 200)
            get.assert_not_called()
            self.assertEqual(self.post(token, ROUTE, endless=True).status_code, 503)
            batch = self.post(token, ROUTE, endless=True).json()["next_round"]
            self.assertEqual(batch["source"], "personal")
            self.assertCountEqual([w["word"] for w in batch["words"]], [c["word"] for c in cards])

    def test_repeated_letters_and_collision(self):
        token = self.issue(("book", "b", "c", "d", "e"))
        result = self.post(token, "ruu" + "r" * 9).json()
        self.assertEqual((result["status"], result["score"]), ("word", 4))
        self.assertEqual(self.post(token, "ruu" + "r" * 6 + "dlu").json(),
                         {"status": "lost", "score": 3, "reason": "self"})
        self.assertEqual(self.post(token, "ruu" + "r" * 9 + "rrr").json(),
                         {"status": "lost", "score": 4, "reason": "wall"})

    def test_turn_and_tail_are_carried_between_words(self):
        token = self.issue()
        self.assertEqual(self.post(token, "ruud").status_code, 422)
        self.assertEqual(self.post(token, "ruu" + "uuu" + "rdl").json(),
                         {"status": "lost", "reason": "self", "score": 2})

    def test_long_body_leaves_space_for_every_letter(self):
        cells = [(x, y) for y in range(13) for x in range(17)]
        body = cells[:snake_check.MAX_LENGTH]
        chosen = snake_check.place(snake_check.CELLS[:13], body)
        self.assertEqual(len(chosen), 13)
        self.assertEqual(set(chosen), set(cells) - set(body))
        self.assertEqual(chosen, snake_check.place(snake_check.CELLS[:13], body))

    def test_limit_does_not_prevent_collecting_letters(self):
        # Заняты 12 полных рядов и начало последнего. Голова в (3, 12).
        path = [(x if y % 2 == 0 else 16 - x, y) for y in range(13) for x in range(17)]
        body = path[:208][::-1]
        cells = snake_check.CELLS[:13]
        letters = dict(zip(path[208:], "abcdefghijxyz"))
        bank = [letters[cell] for cell in snake_check.place(cells, body)]
        word = {"letters": list("abcdefghij")}
        result, finish = snake_check.replay([(word, cells, bank)], "r" * 10, body)
        self.assertEqual(result, {"status": "won", "score": 10, "reason": None})
        self.assertEqual(len(finish), 208)
        self.assertEqual(finish[0], (13, 12))

    def test_wrong_apple(self):
        token = self.issue()
        # Первое слово закончено. Затем идём к (8, 4), где лежит x вместо b.
        self.assertEqual(self.post(token, "ruurrr").json(),
                         {"status": "lost", "score": 1, "reason": "letter"})

    def test_invalid_moves_or_extra_fields(self):
        token = self.issue()
        for moves in ("", "rx", "l", "rl", "ru", "r" * 14, ROUTE + "r", "r" * 6001):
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
