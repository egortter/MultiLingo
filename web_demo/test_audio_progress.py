"""Учёт ответов на аудирование и интервью без голосовых моделей."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app, current_user, data


class AudioProgress(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(app.dependency_overrides, {current_user: lambda: 47}))
        self.save = self.enterContext(patch.object(data, "save_activity"))
        self.client = self.enterContext(TestClient(app))

    def test_listening_scores_a_set_once_and_rejects_invalid_answers(self):
        url = "/api/listening/1-101/check"
        exercise = SimpleNamespace(block="1", answers=(1, 2, 3, 4, 5, 6))
        self.enterContext(patch("parts.listening._exercise", return_value=exercise))
        payload = {"answers": [1, 2, 3, 4, 5, 7], "duration_seconds": 193}
        for invalid in ({"answers": [1] * 6}, {"score": 6}, {"user_id": 88},
                        {"duration_seconds": True}, {"duration_seconds": -1}, {"duration_seconds": 3601}):
            self.assertEqual(self.client.post(url, json={**payload, **invalid}).status_code, 422)
        self.save.assert_not_called()
        response = self.client.post(url, json=payload)
        self.assertEqual(response.json(), {"score": 5, "total": 6, "correct": list(exercise.answers)})
        self.save.assert_called_once_with(47, "listening", 193, 5, 6)

    @patch("app.speaking.interviews", return_value={13: {"questions": ["Where do you live?"]}})
    @patch("app.voice.transcribe", return_value="I live in Moscow")
    def test_only_recognized_interview_answers_reach_tester(self, transcribe, interviews):
        def send(**params):
            return self.client.post("/api/speaking/transcribe", params=params, content=b"recording",
                                    headers={"Content-Type": "audio/webm"})

        answer = {"variant_id": 13, "number": 1, "duration_seconds": 14}
        score = '{"grammar_score":80,"meaning_score":90,"errors":[]}'
        gateway = self.enterContext(patch("parts.lesson_generation.gateway", return_value=score))
        for extra in ({}, {"ai_check": False}):
            stale = send(**answer, **extra)
            self.assertEqual(stale.status_code, 409)
            self.assertIn("Reload", stale.json()["detail"])
        answer["ai_check"] = True
        self.assertEqual(send(duration_seconds=14).status_code, 422)
        self.assertEqual(send(**{**answer, "duration_seconds": 3601}).status_code, 422)
        self.assertEqual(send(**{**answer, "number": 2}).status_code, 404)
        transcribe.assert_not_called()
        self.assertEqual(send().json(), {"text": transcribe.return_value})  # Диктовка в словаре.
        with patch("app.voice.transcribe", side_effect=[ValueError(), RuntimeError()]):
            self.assertEqual(send(**answer).status_code, 422)
            self.assertEqual(send(**answer).status_code, 503)
        self.save.assert_not_called()
        gateway.assert_not_called()
        result = send(**answer, user_id=88).json()
        self.assertEqual(result["text"], transcribe.return_value)
        review = self.client.post("/api/speaking/feedback", json={"ticket": result["ticket"]})
        self.assertIn("85/100", review.json()["feedback"])
        gateway.assert_called_once()
        self.save.assert_called_once_with(47, "speaking", 14, 85, 100)
