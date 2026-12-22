"""Проверки аудио API без микрофона. Реальные модели подключаются по запросу."""
from importlib.util import find_spec
from io import BytesIO
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import wave

from fastapi.testclient import TestClient

from app import app


class SpeakingTests(unittest.TestCase):
    def setUp(self):
        # Для каждого теста отдельная папка с учебными записями.
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(tempfile, "tempdir", folder))
        self.student = TestClient(app)
        self.addCleanup(self.student.close)

    def send_audio(self, content, mime="audio/wav"):
        return self.student.post("/api/speaking/transcribe", content=content,
                                 headers={"Content-Type": mime})

    @patch("app.voice.synthesize", return_value=b"RIFF-test-WAVE")
    def test_only_lesson_clips(self, synthesize):
        prompt = self.student.get("/api/speaking").json()
        for clip in ("line", "example", "station"):
            with self.subTest(clip=clip):
                response = self.student.get(f"/api/speaking/audio/{clip}")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers["content-type"], "audio/wav")
                self.assertEqual(response.content, synthesize.return_value)
                synthesize.assert_called_once_with(prompt[clip] if clip != "station" else "station")
                synthesize.reset_mock()
        self.assertIn(self.student.get("/api/speaking/audio/other").status_code, (404, 422))
        synthesize.assert_not_called()

    @patch("app.voice.transcribe", return_value="Where is the station")
    def test_transcription_is_not_an_attempt(self, transcribe):
        before = self.student.get("/api/me/progress").json()
        for mime in ("audio/webm;codecs=opus", "audio/wav"):
            with self.subTest(mime=mime):
                response = self.send_audio(b"recording", mime)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["text"], transcribe.return_value)
                transcribe.assert_called_once()
                self.assertTrue(transcribe.call_args.args[0].closed)
                transcribe.reset_mock()
        self.assertEqual(self.student.get("/api/me/progress").json(), before)

    @patch("app.voice.transcribe")
    def test_invalid_upload_is_rejected_before_recognition(self, transcribe):
        self.assertEqual(self.send_audio(b"").status_code, 422)
        self.assertEqual(self.send_audio(b"text", "text/plain").status_code, 415)
        transcribe.assert_not_called()

    @staticmethod
    def wav(seconds, rate=16000):
        buffer = BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setparams((1, 2, rate, 0, "NONE", "NONE"))
            wav.writeframes(b"\x00\x40" * (rate * seconds))
        return buffer.getvalue()

    @unittest.skipUnless(find_spec("av"), "Нужен PyAV из requirements-audio.txt")
    @patch("parts.voice._check_models")
    def test_short_and_long_recordings_reach_recognizer_in_full(self, check_models):
        def recognize(path):
            self.assertIsInstance(path, str)
            self.assertEqual(Path(path).read_bytes(), payload)
            return {"is_english_only": True, "text": "END OF RECORDING"}

        model = Mock()
        model.stt_by_path.side_effect = recognize
        with patch.dict(sys.modules, {"Audio.stt_by_path": model}):
            for seconds in (1, 70):
                with self.subTest(seconds=seconds):
                    payload = self.wav(seconds)
                    response = self.send_audio(payload)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json(), {"text": "End of recording"})
        self.assertEqual(model.stt_by_path.call_count, 2)
        for call in model.stt_by_path.call_args_list:
            self.assertFalse(Path(call.args[0]).exists())
        self.assertEqual(len(check_models.call_args.args), 4)
        self.assertTrue(all("gigaspeech" in name for name in check_models.call_args.args))

    @patch("parts.voice._write_wav")
    @patch("parts.voice._check_speech_files")
    def test_transcript_requires_text_and_english(self, check_files, write_wav):
        model = Mock()
        model.stt_by_path.side_effect = [
            {"text": "   ", "is_english_only": True},
            {"text": "Mixed speech", "is_english_only": False, "status": "OK"},
            RuntimeError("model error"),
        ]
        with patch.dict(sys.modules, {"Audio.stt_by_path": model}):
            for code in (422, 422, 503):
                self.assertEqual(self.send_audio(self.wav(1)).status_code, code)
                self.assertFalse(Path(model.stt_by_path.call_args.args[0]).exists())

    @unittest.skipUnless(find_spec("av"), "Нужен PyAV из requirements-audio.txt")
    @patch("parts.voice.MAX_SECONDS", 1)
    @patch("parts.voice._check_speech_files")
    def test_host_limit_applies_to_decoded_audio(self, check_files):
        model = Mock()
        with patch.dict(sys.modules, {"Audio.stt_by_path": model}):
            self.assertEqual(self.send_audio(self.wav(2, 8000)).status_code, 422)
            self.assertEqual(self.send_audio(b"RIFF1234WAVEbad").status_code, 422)
            model.stt_by_path.assert_not_called()

    @unittest.skipUnless(os.environ.get("MULTILINGO_TEST_AUDIO") == "1", "Проверка с моделями выключена")
    def test_real_speaking_example(self):
        example = self.student.get("/api/speaking/audio/example")
        self.assertEqual(example.status_code, 200)
        result = self.send_audio(example.content)
        self.assertEqual(result.status_code, 200)
        self.assertGreaterEqual(len(result.json()["text"].split()), 3)

    @patch("app.voice.transcribe", side_effect=[ValueError(), RuntimeError()])
    def test_unreadable_audio_and_unavailable_model(self, transcribe):
        self.assertEqual(self.send_audio(b"x" * (2 * 1024 * 1024 + 1)).status_code, 422)
        self.assertTrue(transcribe.call_args.args[0].closed)
        self.assertEqual(self.send_audio(b"recording").status_code, 503)
        self.assertTrue(transcribe.call_args.args[0].closed)
        self.assertEqual(self.student.get("/api/me/progress").json()["attempts"], 0)

    @patch("app.voice.synthesize", side_effect=RuntimeError())
    def test_unavailable_voice(self, synthesize):
        self.assertEqual(self.student.get("/api/speaking/audio/line").status_code, 503)
