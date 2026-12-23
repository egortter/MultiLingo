"""Озвучка словаря. Тесты работают без установки голосовых моделей."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app import app, sessions, vocabulary, voice


class VocabularyAudioTests(unittest.TestCase):
    def setUp(self):
        cards = patch("app.vocabulary.get_words", return_value={"cards": [
            {"word": "station", "meaning": "A place for trains.", "translation": "станция"}
        ]})
        cards.start()
        self.addCleanup(cards.stop)
        self.student = TestClient(app)
        self.addCleanup(self.student.close)

    def listen(self, word):
        return self.student.get("/api/vocabulary/audio", params={"word": word})

    @patch("app.voice.synthesize", return_value=b"RIFF-test-WAVE")
    def test_saved_word(self, synthesize):
        word = self.student.get("/api/vocabulary").json()["cards"][0]["word"]
        result = self.listen(word)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers["content-type"], "audio/wav")
        self.assertEqual(result.content, synthesize.return_value)
        synthesize.assert_called_once_with(word)
        self.assertEqual(self.student.get("/api/me/progress").json()["attempts"], 0)

    @patch("app.voice.synthesize")
    def test_only_current_dictionary(self, synthesize):
        with patch("app.vocabulary.get_words", return_value={"cards": []}):
            self.assertEqual(self.listen("station").status_code, 404)
        self.assertEqual(self.listen("../output.wav").status_code, 404)
        self.assertEqual(self.student.get("/api/vocabulary/audio").status_code, 422)
        synthesize.assert_not_called()

    @patch("app.voice.synthesize", side_effect=RuntimeError())
    def test_word_list_works_without_voice(self, synthesize):
        self.assertEqual(self.listen("station").status_code, 503)
        self.assertEqual(self.student.get("/api/vocabulary").status_code, 200)

    @patch("parts.voice._check_models")
    def test_uses_returned_path_and_cleans_up(self, check_models):
        def generate(text, output_filename):
            # У функции может быть своё имя для результата.
            path = Path(output_filename).with_name("result.wav")
            path.write_bytes(b"RIFF-test-WAVE")
            return str(path)

        tts = Mock(side_effect=generate)
        voice.synthesize.cache_clear()
        self.addCleanup(voice.synthesize.cache_clear)
        with patch.dict(sys.modules, {"Audio.script_tts": Mock(text_to_speech=tts)}):
            for _ in range(2):
                self.assertEqual(self.listen("station").content, b"RIFF-test-WAVE")
        tts.assert_called_once()
        self.assertEqual(tts.call_args.args, ("station",))
        self.assertFalse(Path(tts.call_args.kwargs["output_filename"]).parent.exists())


class VocabularyRemovalTests(unittest.TestCase):
    def test_owner_from_session_and_cache_invalidation(self):
        vocabulary._cached_details.cache_clear()
        self.addCleanup(vocabulary._cached_details.cache_clear)
        data = {"word": "train station"}
        with TestClient(app) as client, patch.object(vocabulary, "hidden_words", return_value=set()), \
                patch.object(vocabulary, "_call") as call:
            def remove(payload):
                return client.post("/api/vocabulary/remove", json=payload)

            for invalid in ({"word": " "}, {"word": 1}, {"word": "x" * 241}, {**data, "user_id": 88}):
                self.assertEqual(remove(invalid).status_code, 422)
            call.assert_not_called()
            call.return_value = {"removed": False}
            self.assertEqual(remove(data).status_code, 404)
            call.return_value = {**data, "example": {"en": "The train station.", "ru": "Вокзал."}}
            self.assertEqual(client.post("/api/vocabulary/details", json=data).status_code, 200)
            call.return_value = {"removed": True}
            self.assertEqual(remove(data).json(), {"removed": True})
            uid = sessions[client.cookies["multilingo_demo"]]
            call.assert_called_with("remove", uid, data["word"])
            call.side_effect = vocabulary.MissingWord
            self.assertEqual(client.post("/api/vocabulary/details", json=data).status_code, 404)

    def test_database_failure_does_not_report_success(self):
        with TestClient(app) as client, patch.object(vocabulary, "_call", side_effect=vocabulary.Unavailable):
            self.assertEqual(client.post("/api/vocabulary/remove", json={"word": "home"}).status_code, 503)
