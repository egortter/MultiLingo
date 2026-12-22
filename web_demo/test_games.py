"""Из web_demo запустить python -m unittest -v test_games."""
from collections import Counter
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import app, current_user, sessions, vocabulary
from parts import games


class SnakeTests(unittest.TestCase):
    def setUp(self):
        self.student = TestClient(app)
        self.addCleanup(self.student.close)

    def test_round_uses_session_and_ignores_forged_id(self):
        with TestClient(app) as other, patch.object(vocabulary, "get_words") as get_words:
            # Гостевые cookie назначает тот же сервер, который обслуживает страницу игры.
            self.student.get("/api/me")
            other.get("/api/me")
            first_id = sessions[self.student.cookies["multilingo_demo"]]
            second_id = sessions[other.cookies["multilingo_demo"]]
            self.assertNotEqual(first_id, second_id)
            decks = {first_id: ["moon", "sun", "star", "sky", "cloud"],
                     second_id: ["cat", "dog", "bird", "frog", "fox"]}

            def read(user_id):
                return {"cards": [{"word": word, "meaning": "Подсказка"} for word in decks[user_id]]}

            get_words.side_effect = read
            for client, own, forged in ((self.student, first_id, second_id), (other, second_id, first_id)):
                get_words.reset_mock()
                response = client.get("/api/games/snake", params={"user_id": forged})
                self.assertEqual(response.status_code, 200)
                self.assertIn("no-store", response.headers["cache-control"])
                get_words.assert_called_once_with(own)
                payload = response.json()
                self.assertEqual(set(payload), {"source", "available", "words"})
                self.assertEqual((payload["source"], payload["available"]), ("personal", 5))
                self.assertCountEqual([row["word"] for row in payload["words"]], decks[own])

    def test_site_passes_cards_to_eng_games_without_local_database(self):
        cards = [{"word": word, "translation": "подсказка"}
                 for word in ("moon", "sun", "star", "sky", "cloud", "rain")]
        with patch.object(games.start, "get_user_cards", side_effect=AssertionError("local DB")), \
                patch.object(games.start, "prepare_round", wraps=games.start.prepare_round) as prepare:
            result = games.snake_round(cards)
        prepare.assert_called_once_with([(card["word"], "подсказка", 2.5) for card in cards])
        self.assertEqual((result["source"], result["available"]), ("personal", 6))
        self.assertEqual(len(result["words"]), 5)
        self.assertEqual(len({entry["word"] for entry in result["words"]}), 5)

    def test_session_required_even_for_demo(self):
        def logged_out():
            raise HTTPException(401, "Войди в аккаунт.")

        with patch.dict(app.dependency_overrides, {current_user: logged_out}), \
                patch.object(vocabulary, "get_words") as get_words:
            for path in ("/api/games/snake?user_id=12", "/api/games/snake?demo=true"):
                self.assertEqual(self.student.get(path).status_code, 401)
            get_words.assert_not_called()

    def test_only_unique_playable_words_with_a_clue_count(self):
        cards = [
            {"word": " Apple ", "translation": " яблоко ", "meaning": "fruit"},
            {"word": "apple", "translation": "дубликат"},
            {"word": "school", "translation": "   ", "meaning": "место учёбы"},
            {"word": "card", "translation": "карта"},
            {"word": "watermelon", "translation": "арбуз"},
            {"word": "without", "translation": "", "meaning": None},
            {"word": "a-b", "translation": "дефис"},
            {"word": "I'm", "translation": "я"},
            {"word": "ice cream", "translation": "мороженое"},
            {"word": "дверь", "translation": "door"},
            {"word": "abcdefghijk", "translation": "11 букв"},
        ]
        short = games.snake_round(cards)
        self.assertEqual((short["available"], short["source"]), (4, "demo"))
        self.assertEqual([row["word"] for row in short["words"]], ["apple", "house", "water", "chair", "bread"])
        ready = games.snake_round(cards + [{"word": "song", "translation": "песня"}])
        self.assertEqual((ready["available"], ready["source"]), (5, "personal"))
        rows = {row["word"]: row for row in ready["words"]}
        self.assertEqual(rows["apple"]["definition"], "яблоко")
        self.assertEqual(rows["school"]["definition"], "место учёбы")
        self.assertEqual(set(rows), {"apple", "school", "card", "watermelon", "song"})
        for word, row in rows.items():
            self.assertEqual(set(row), {"word", "definition", "bank"})
            self.assertEqual(len(row["bank"]), len(word) + 3)
            self.assertTrue(Counter(word) <= Counter(row["bank"]))
            self.assertTrue(all(c in "abcdefghijklmnopqrstuvwxyz" for c in row["bank"]))

    def test_legacy_words_are_not_personal(self):
        with patch.object(vocabulary, "get_words", return_value={"learned": [], "upcoming": []}):
            payload = self.student.get("/api/games/snake").json()
        self.assertEqual((payload["source"], payload["available"]), ("demo", 0))
        self.assertEqual(payload["words"][0]["word"], "apple")

    def test_failed_dictionary_requires_explicit_demo(self):
        with patch.object(vocabulary, "get_words", side_effect=RuntimeError("internal")) as get_words:
            response = self.student.get("/api/games/snake")
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("internal", response.text)
            demo = self.student.get("/api/games/snake?demo=true").json()
            self.assertEqual((demo["source"], len(demo["words"])), ("demo", 5))
            self.assertEqual(get_words.call_count, 1)
