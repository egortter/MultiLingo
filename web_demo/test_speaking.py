"""Проверки аудио API без микрофона и загрузки моделей."""
from io import BytesIO
import sys
import unittest
from unittest.mock import Mock, patch
import wave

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
                transcribe.assert_called_once()
                self.assertTrue(transcribe.call_args.args[0].closed)
                transcribe.reset_mock()
        self.assertEqual(self.student.get("/api/me/progress").json(), before)

    @patch("app.voice.transcribe")
    def test_invalid_upload_is_rejected_before_recognition(self, transcribe):
        self.assertEqual(self.send_audio(b"").status_code, 422)
        self.assertEqual(self.send_audio(b"text", "text/plain").status_code, 415)
        transcribe.assert_not_called()

    @patch("parts.voice._check_models")
    def test_short_and_long_recordings_reach_recognizer_in_full(self, check_models):
        def recognize(source, *, container_format):
            self.assertEqual(container_format, "wav")
            self.assertTrue(source.mode.startswith("r"))
            self.assertEqual(source.read(), payload)
            return {"verdict": "OK", "text": "End of recording"}

        model = Mock(side_effect=recognize)
        modules = {"av": Mock(), "Audio.script_stt": Mock(recognize=model)}
        with patch.dict(sys.modules, modules):
            for seconds in (1, 70):
                with self.subTest(seconds=seconds):
                    buffer = BytesIO()
                    with wave.open(buffer, "wb") as wav:
                        wav.setparams((1, 2, 16000, 0, "NONE", "NONE"))
                        wav.writeframes(b"\x00\x00" * (16000 * seconds))
                    payload = buffer.getvalue()
                    response = self.send_audio(payload)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json()["text"], "End of recording")
                    self.assertTrue(model.call_args.args[0].closed)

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
