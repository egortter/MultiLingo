"""Проверка словаря и маршрута кроссворда. Запуск из web_demo."""
from unittest import TestCase
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import app, current_user, sessions, vocabulary
from parts import games
from parts.travel_words import WORDS


class CrosswordTests(TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.cards = [
            {"word": word, "meaning": meaning, "translation": translation}
            for word, (translation, meaning, _) in WORDS.items()
        ]

    def test_owner_clues_and_order(self):
        cards = [dict(card, meaning="My " + card["meaning"]) for card in self.cards]
        with patch.object(vocabulary, "get_words", return_value={"cards": cards}) as load, \
                patch.object(vocabulary, "hidden_words", return_value={"bridge"}) as hidden:
            response = self.client.get("/api/games/crossword?user_id=815")
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["cache-control"])
        owner = sessions[self.client.cookies["multilingo_demo"]]
        load.assert_called_once_with(owner)
        hidden.assert_called_once_with(owner)
        data = response.json()
        self.assertEqual((data["available"], data["source"]), (len(cards) - 1, "personal"))
        self.assertTrue(8 <= len(data["words"]) <= 15)
        for index, entry in enumerate(data["words"], 1):
            self.assertNotEqual(entry["word"], "bridge")
            translation, meaning, _ = WORDS[entry["word"]]
            self.assertEqual(entry["definition"], "My " + meaning)
            self.assertEqual(entry["translation"], translation)
            self.assertEqual(entry["number"], index)

    def test_incomplete_hidden_duplicate_and_disconnected_cards(self):
        cards = self.cards[:7] + [
            dict(self.cards[0], word=" BRIDGE "), dict(self.cards[0], word="new word"),
            dict(self.cards[7], meaning="  -  "), dict(self.cards[8], translation=""),
            dict(self.cards[9], meaning=None), dict(self.cards[10], translation="-"),
        ]
        data = games.crossword_round(cards, hidden={"adventure"})
        self.assertEqual((data["source"], data["available"]), ("demo", 7))
        self.assertNotIn("adventure", [row["word"] for row in data["words"]])
        self.assertGreaterEqual(len(data["words"]), 8)
        disconnected = [dict(cards[0], word=c * 3) for c in "abcdefgh"]
        self.assertEqual(games.crossword_round(disconnected)["source"], "demo")
        with self.assertRaises(games.InsufficientWords):
            games.crossword_round([], hidden=set(WORDS))

    def test_login_and_dictionary_errors(self):
        def logged_out():
            raise HTTPException(401)
        with patch.object(vocabulary, "get_words", side_effect=vocabulary.Unavailable) as load:
            with patch.dict(app.dependency_overrides, {current_user: logged_out}):
                self.assertEqual(self.client.get("/api/games/crossword").status_code, 401)
            load.assert_not_called()
            self.assertEqual(self.client.get("/api/games/crossword").status_code, 503)
