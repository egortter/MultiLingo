"""Учёт решённых кроссвордов и филвордов через API сайта."""
from unittest import TestCase
from unittest.mock import ANY, patch

from fastapi.testclient import TestClient

from app import app, data, sessions, vocabulary
from parts.travel_words import WORDS


CROSSWORD = "/api/games/crossword"
FILLWORD = "/api/games/fillword"


class PuzzleProgressTests(TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.client.get("/api/me")
        self.uid = sessions[self.client.cookies["multilingo_demo"]]
        self.save = self.enterContext(patch.object(data, "save_activity"))
        self.dictionary = self.enterContext(patch.object(vocabulary, "get_words"))
        self.hidden = self.enterContext(patch.object(vocabulary, "hidden_words", return_value=set()))

    def crossword(self, demo=False):
        cards = [{"word": word, "meaning": meaning, "translation": translation}
                 for word, (translation, meaning, _) in WORDS.items()]
        self.dictionary.return_value = {"cards": [] if demo else cards}
        response = self.client.get(CROSSWORD)
        self.assertEqual(response.status_code, 200)
        puzzle = response.json()
        self.assertEqual(puzzle["source"], "demo" if demo else "personal")
        answers = [row["word"] for row in puzzle["words"]]
        return {"round_id": puzzle["round_id"], "duration_seconds": 30,
                "answers": answers, "first_answers": [None] * len(answers)}

    def fillword(self, size=8):
        self.dictionary.return_value = {"cards": [
            {"word": "train", "translation": "поезд"}, {"word": "map", "translation": "карта"},
        ]}
        # TRAIN и MAP пересекаются в A. Вертикальное слово найдено первым.
        board = {
            "rows": [s.ljust(size, "X") for s in ("XXM", "TRAIN", "XXP")] + ["X" * size] * (size - 3),
            "words": [{"row": 1, "col": 0, "direction": "across", "length": 5},
                      {"row": 0, "col": 2, "direction": "down", "length": 3}],
        }
        response = self.client.post(FILLWORD, json=board)
        self.assertEqual(response.status_code, 200, response.text)
        return board, {"round_id": response.json()["round_id"], "duration_seconds": 30,
                       "paths": [[2, 2 * size + 2], [size, size + 4]]}

    def reject(self, url, body, changes):
        for change in changes:
            with self.subTest(change=change):
                result = self.client.post(url, json={**body, **change})
                self.assertEqual(result.status_code, 422, result.text)
        self.save.assert_not_called()

    def complete_twice(self, url, body):
        with TestClient(app) as other:
            self.assertEqual(other.post(url + "/check", json=body).status_code, 410)
        self.save.assert_not_called()
        for _ in range(2):
            response = self.client.post(url + "/check", json=body)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertTrue(response.json()["saved"])
        self.save.assert_called_once()
        seconds = self.save.call_args.args[2]
        self.assertGreaterEqual(seconds, 0)
        self.assertLessEqual(seconds, body["duration_seconds"])

    def test_crossword_checks_answers_and_attributes_errors_to_issued_words(self):
        body = self.crossword()
        answers = body["answers"]
        word = answers[0]
        letter = "z" if word[0] != "z" else "x"
        remaining = body["first_answers"][1:]
        self.reject(CROSSWORD + "/check", body, [
            {"answers": answers[:-1]}, {"answers": [letter + word[1:], *answers[1:]]},
            {"first_answers": remaining},
            {"first_answers": [{"index": 0, "letter": word[0]}, *remaining]},
            {"first_answers": [{"index": len(word), "letter": letter}, *remaining]},
            {"first_answers": [{"index": 0, "letter": "foreign"}, *remaining]},
            {"observations": []}, {"duration_seconds": -1}, {"user_id": 1},
        ])
        body["first_answers"][0] = {"index": 0, "letter": letter}
        self.complete_twice(CROSSWORD, body)
        self.save.assert_called_once_with(self.uid, "minigame_crossword", ANY, observations=[
            {"item_type": "word", "key": word, "display": WORDS[word][0], "is_correct": False},
        ])

    def test_crossword_clean_round_has_no_mistakes(self):
        self.complete_twice(CROSSWORD, self.crossword())
        self.save.assert_called_once_with(self.uid, "minigame_crossword", ANY)

    def test_crossword_demo_counts_without_adding_sample_words_for_review(self):
        body = self.crossword(demo=True)
        letter = "z" if body["answers"][0][0] != "z" else "x"
        body["first_answers"][0] = {"index": 0, "letter": letter}
        self.complete_twice(CROSSWORD, body)
        self.save.assert_called_once_with(self.uid, "minigame_crossword", ANY)

    def test_fillword_checks_grid_and_dictionary_membership_before_start(self):
        board, _ = self.fillword()
        first, second = board["words"]
        self.reject(FILLWORD, board, [
            {"rows": board["rows"][:-1]},
            {"rows": ["XXZXXXXX", *board["rows"][1:]]},  # ZAP отсутствует в словаре.
            {"words": [first, first]},
            {"words": [dict(first, col=7), second]},
            {"words": [first, dict(second, direction="diagonal")]},
            {"words": [first, dict(second, length=2)]},
            {"user_id": 1},
        ])
        self.hidden.return_value = {"map"}
        self.reject(FILLWORD, board, [{}])

    def test_fillword_checks_all_paths_once_in_any_order(self):
        for size in (8, 10, 12):
            with self.subTest(size=size):
                self.save.reset_mock()
                _, body = self.fillword(size)
                down, across = body["paths"]
                self.reject(FILLWORD + "/check", body, [
                    {"paths": [down]}, {"paths": [down, down]},
                    {"paths": [across, down[::-1]]}, {"paths": [down, [size, size + 3]]},
                    {"paths": [down, [0, size ** 2]]}, {"duration_seconds": 3601},
                    {"user_id": 1}, {"score": 99}, {"observations": []},
                ])
                self.complete_twice(FILLWORD, body)
                self.save.assert_called_once_with(self.uid, "minigame_fillword", ANY)

    def test_round_ids_are_specific_to_the_game_and_expire(self):
        crossword = self.crossword()
        _, fillword = self.fillword()
        for url, body, other in ((CROSSWORD, crossword, fillword), (FILLWORD, fillword, crossword)):
            with self.subTest(url=url):
                swapped = dict(body, round_id=other["round_id"])
                self.assertEqual(self.client.post(url + "/check", json=swapped).status_code, 410)
                with patch("parts.game_progress.monotonic", return_value=float("inf")):
                    self.assertEqual(self.client.post(url + "/check", json=body).status_code, 410)
        self.save.assert_not_called()
