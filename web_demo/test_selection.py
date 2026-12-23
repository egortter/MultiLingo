"""Проверка API без запросов к моделям или пользовательской базе."""
from unittest.mock import patch
import unittest

from fastapi.testclient import TestClient

from app import app, vocabulary


CARD = {"word": "journey", "meaning": "A trip.", "translation": "путешествие"}


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.student = TestClient(app)
        self.addCleanup(self.student.close)

    @patch("parts.vocabulary._call")
    def test_guest_ids_come_from_session(self, call):
        call.return_value = {"added": True, "card": CARD}
        result = self.student.post("/api/vocabulary", json={"text": "Journey!"})
        self.assertEqual(result.json(), call.return_value)
        action, guest, word = call.call_args.args
        self.assertEqual((action, word), ("add", "journey"))
        call.return_value = {"cards": [CARD]}
        self.assertEqual(self.student.get("/api/vocabulary").json(), call.return_value)
        call.assert_called_with("list", guest)
        with TestClient(app) as other:
            other.get("/api/vocabulary")
            self.assertNotEqual(call.call_args.args[1], guest)

    @patch("parts.vocabulary._call")
    def test_one_word(self, call):
        call.return_value = {"added": False, "card": CARD}
        for selection, expected in [("JOURNEY", "journey"), ("It’s", "it's"), ("well‑known", "well-known")]:
            result = self.student.post("/api/vocabulary", json={"text": selection})
            self.assertEqual(result.status_code, 200)
            self.assertEqual(call.call_args.args[-1], expected)
        call.reset_mock()
        for text in ("", " ", "two words", "a,b", "345", "../../example", "a" * 65, "a--b"):
            self.assertEqual(self.student.post("/api/vocabulary", json={"text": text}).status_code, 422)
        call.assert_not_called()

    @patch("parts.vocabulary._call", return_value={"translation": "вокзал"})
    @patch("app.voice.synthesize", return_value=b"RIFF-test-WAVE")
    def test_phrase(self, audio, call):
        body = {"text": " Train\n station "}
        response = self.student.post("/api/selection/translate", json=body)
        self.assertEqual(response.json(), call.return_value)
        self.assertEqual(call.call_args.args[-1], "Train station")
        response = self.student.post("/api/selection/audio", json=body)
        self.assertEqual(response.headers["content-type"], "audio/wav")
        audio.assert_called_once_with("Train station")

    @patch("parts.vocabulary._call")
    @patch("app.voice.synthesize")
    def test_invalid_requests(self, audio, call):
        for path in ("vocabulary", "selection/translate", "selection/audio"):
            for body in ({"text": "hi", "user_id": 1}, {"text": "a" * 241},
                         {"text": "<script>"}, {"text": " "}, {"text": 1}):
                self.assertEqual(self.student.post("/api/" + path, json=body).status_code, 422)
        audio.assert_not_called()
        call.assert_not_called()

    @patch("parts.vocabulary._call")
    def test_failures_do_not_fake_success(self, call):
        for error, code in ((vocabulary.Busy, 429), (vocabulary.Unavailable, 503)):
            call.side_effect = error
            self.assertEqual(self.student.post("/api/vocabulary", json={"text": "journey"}).status_code, code)
            self.assertEqual(self.student.get("/api/vocabulary").status_code, code)

    @patch("parts.vocabulary._call")
    def test_queue_and_grades_use_the_same_session(self, call):
        call.return_value = {"cards": [CARD], "total": 1}
        self.assertEqual(self.student.get("/api/cards").json(), call.return_value)
        action, guest = call.call_args.args
        self.assertEqual(action, "cards")
        for level in range(1, 5):
            call.return_value = {"saved": True}
            data = {"word": "journey", "level": level}
            self.assertEqual(self.student.post("/api/cards/answer", json=data).json(), {"saved": True})
            call.assert_called_with("answer", guest, "journey", level)
        call.return_value = {"saved": False}
        self.assertEqual(self.student.post("/api/cards/answer", json=data).status_code, 409)

    @patch("parts.vocabulary._call")
    def test_invalid_grade_or_user(self, call):
        invalid = [{"word": "journey", "level": value} for value in (0, 5, "1", True, 2.0, None)]
        invalid += [{"word": " ", "level": 1}, {"word": "journey", "level": 2, "user_id": 88}]
        for data in invalid:
            self.assertEqual(self.student.post("/api/cards/answer", json=data).status_code, 422)
        self.assertEqual(self.student.post("/api/vocabulary/details",
                                           json={"word": "hand", "user_id": 88}).status_code, 422)
        call.assert_not_called()

    @patch("parts.vocabulary._call")
    def test_candidate_example_and_addition(self, call):
        self.addCleanup(vocabulary._cached_details.cache_clear)
        data = {"word": "train station"}
        call.return_value = {**data, "example": {"en": "At the train station.", "ru": "На вокзале."}}
        for _ in range(2):
            self.assertEqual(self.student.post("/api/vocabulary/details", json=data).json(), call.return_value)
        _, guest, _ = call.call_args.args
        call.assert_called_once_with("details", guest, data["word"])
        brief = {**data, "include_example": False}
        call.return_value = {"word": data["word"], "translation": "вокзал", "meaning": "A station."}
        for _ in range(2):
            self.assertEqual(self.student.post("/api/vocabulary/details", json=brief).json(), call.return_value)
        self.assertEqual(call.call_count, 2)
        call.assert_called_with("definition", guest, data["word"])
        self.assertEqual(self.student.post("/api/vocabulary/details", json={**brief, "include_example": "false"}).status_code, 422)
        with TestClient(app) as other:
            other.post("/api/vocabulary/details", json=data)
            self.assertNotEqual(call.call_args.args[1], guest)
        call.return_value = {"added": True, "card": data}
        result = self.student.post("/api/vocabulary", json={"text": data["word"], "relative": True})
        self.assertEqual(result.status_code, 200)
        call.assert_called_with("relative", guest, data["word"])
        call.side_effect = vocabulary.MissingWord
        self.assertEqual(self.student.post("/api/vocabulary/details", json={"word": "other"}).status_code, 404)

    @patch("parts.vocabulary._call")
    def test_retry_incomplete_example_then_cache_both_sides(self, call):
        self.addCleanup(vocabulary._cached_details.cache_clear)
        data = {"word": "journey"}
        incomplete = {**CARD, "example": {"en": "Our journey.", "ru": " "}}
        complete = {**CARD, "example": {"en": "A long journey.", "ru": "Долгое путешествие."}}
        call.side_effect = [incomplete, complete]
        for expected in [incomplete, complete, complete]:
            response = self.student.post("/api/vocabulary/details", json=data)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), expected)
        self.assertEqual(call.call_count, 2)

    def test_shared_menu(self):
        self.assertEqual(self.student.get("/cards.html").status_code, 200)
        self.assertIn("cards.html", self.student.get("/vocabulary.html").text)
        for name in ("header.js", "selection.js", "selection.css"):
            self.assertEqual(self.student.get("/src/" + name).status_code, 200)
        self.assertIn("selection.js", self.student.get("/src/header.js").text)
        self.assertEqual(self.student.get("/dictionary_service.py").status_code, 404)


class DictionaryRequests(unittest.TestCase):
    def test_accounts_follow_the_configured_database(self):
        import os
        with patch.dict(os.environ, {"MULTILINGO_ACCOUNT_MODE": "1", "ENGLISH_APP_DB_PATH": "",
                                     "MULTILINGO_WORDS_SOCKET": "local",
                                     "MULTILINGO_DB_PATH": "/var/lib/multilingo-web/site.sqlite3"}):
            self.assertEqual(vocabulary._scope(), "account")
            with patch.object(vocabulary, "RUN", "new-run"):
                self.assertEqual(vocabulary._scope(), "account")
            os.environ["MULTILINGO_DB_PATH"] = "/tmp/test.sqlite3"
            self.assertEqual(vocabulary._scope(), "account")
            self.assertEqual(vocabulary._account_path(), "/tmp/test.sqlite3")
            os.environ["MULTILINGO_DB_PATH"] = "/var/lib/multilingo-web/site.sqlite3"
            os.environ["MULTILINGO_ACCOUNT_MODE"] = "0"
            self.assertEqual(vocabulary._scope(), vocabulary.RUN)

    def test_same_word_joins_without_taking_another_slot(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        started, joined, release = Event(), Event(), Event()

        def request(action, uid, word):
            if uid == 11:
                started.set()
                self.assertTrue(release.wait(5))
            return {"added": True, "card": CARD}

        real_result = vocabulary.Future.result

        def observe(future, *args, **kwargs):
            joined.set()
            return real_result(future, *args, **kwargs)

        with patch.object(vocabulary, "_call", side_effect=request) as call, ThreadPoolExecutor(2) as pool:
            first = pool.submit(vocabulary.add_word, "Journey", 11)
            try:
                self.assertTrue(started.wait(5))
                with patch.object(vocabulary.Future, "result", observe):
                    second = pool.submit(vocabulary.add_word, "journey", 11)
                    self.assertTrue(joined.wait(5))
                with self.assertRaises(vocabulary.Busy):
                    vocabulary.add_word("other", 11)
                self.assertTrue(vocabulary.add_word("journey", 43)["added"])
            finally:
                release.set()
            self.assertTrue(first.result()["added"])
            self.assertEqual(second.result(), {"added": False, "card": CARD})
            self.assertEqual(call.call_count, 2)
            self.assertEqual(vocabulary._pending, {})

    def test_failure_does_not_leave_write_lock(self):
        with patch.object(vocabulary, "_call", side_effect=[vocabulary.Unavailable(),
                                                           {"added": True, "card": CARD}]):
            with self.assertRaises(vocabulary.Unavailable):
                vocabulary.add_word("journey", 11)
            self.assertTrue(vocabulary.add_word("journey", 11)["added"])
