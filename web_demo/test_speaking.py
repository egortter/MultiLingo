"""Проверки аудио API без микрофона и загрузки моделей."""
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app


class SpeakingTests(unittest.TestCase):
    def setUp(self):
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
                transcribe.assert_called_once_with(b"recording")
                transcribe.reset_mock()
        self.assertEqual(self.student.get("/api/me/progress").json(), before)

    @patch("app.voice.transcribe")
    def test_invalid_upload_is_rejected_before_recognition(self, transcribe):
        self.assertEqual(self.send_audio(b"").status_code, 422)
        self.assertEqual(self.send_audio(b"text", "text/plain").status_code, 415)
        self.assertEqual(self.send_audio(b"x" * (2 * 1024 * 1024 + 1)).status_code, 413)
        transcribe.assert_not_called()

    @patch("app.voice.transcribe", side_effect=[ValueError(), RuntimeError()])
    def test_unreadable_audio_and_unavailable_model(self, transcribe):
        self.assertEqual(self.send_audio(b"broken").status_code, 422)
        self.assertEqual(self.send_audio(b"recording").status_code, 503)
        self.assertEqual(self.student.get("/api/me/progress").json()["attempts"], 0)

    @patch("app.voice.synthesize", side_effect=RuntimeError())
    def test_unavailable_voice(self, synthesize):
        self.assertEqual(self.student.get("/api/speaking/audio/line").status_code, 503)
