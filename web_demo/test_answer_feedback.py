"""Проверка грамматики, письма и интервью без настоящих записей и сетевых вызовов."""
import json
from pathlib import Path
import unittest
from threading import Event
from unittest.mock import patch

from fastapi.testclient import TestClient
from fastapi import HTTPException

from app import app, current_user, data
from parts import answer_feedback, lesson_tasks
from parts.checking import Tester

SAMPLE = Path(__file__).parent / "parts/sample_lesson.json"
PASS = '{"grammar_score": 80, "meaning_score": 60, "errors": ["Check the verb."]}'
FAIL = '{"grammar_score": 80, "meaning_score": 58, "errors": []}'
ANSWER = "At the weekend I like to play chess with my friends and learn how to play new games at the library."


class AnswerFeedback(unittest.TestCase):
    def setUp(self):
        self.gateway = self.enterContext(patch("parts.lesson_generation.gateway", return_value=PASS))
        self.client = self.enterContext(TestClient(app))

    def test_explanation_uses_the_submitted_sentence_and_cannot_grade_it(self):
        instruction = "Fix the mistake. Focus on present perfect."
        original = "I have saw this movie before."
        solution = "I have seen this movie before."
        tip = {"mistake": "saw", "correction": "seen",
               "reason": "After have, use the past participle of see."}
        tester = Tester(ai_ask=self.gateway)
        self.gateway.return_value = json.dumps({**tip, "correct": True, "score": 100})
        self.assertEqual(tester.explain_grammar(instruction, original, original, [solution]), tip)
        with self.assertRaises(ValueError):
            tester.explain_grammar(instruction, original, "I has seen this movie before.", [solution])
        self.gateway.return_value = json.dumps(dict(tip, mistake="has", correction="have"))
        result = tester.explain_grammar(instruction, original, "I has seen this movie before.", [solution])
        self.assertEqual(result["mistake"], "has")
        self.assertIn("I has seen", self.gateway.call_args.args[0])

    def test_grammar_ticket_is_private_single_use_and_does_not_save_a_second_attempt(self):
        url = "/api/grammar/feedback"
        answer = "We were wait for the train when it started to snow."
        result = self.client.post("/api/attempts", json={"exercise_id": 105, "answer": answer}).json()
        self.assertFalse(result["correct"])
        self.assertIn("Try again", result["feedback"])
        body = {"ticket": result["explanation_ticket"]}
        self.assertEqual(self.client.post(url, json=dict(body, answer="New text")).status_code, 422)
        with patch.dict(app.dependency_overrides, {current_user: lambda: -1}):
            self.assertEqual(self.client.post(url, json=body).status_code, 404)
        self.gateway.assert_not_called()
        tip = {"mistake": "wait", "correction": "waiting", "reason": "Use the -ing form after were here."}
        self.gateway.return_value = json.dumps(tip)
        response = self.client.post(url, json=body)
        self.assertEqual(response.json(), {"explanation": tip})
        self.assertIn("no-store", response.headers["cache-control"])
        self.assertEqual(self.client.post(url, json=body).status_code, 404)
        self.gateway.assert_called_once()
        self.assertIn(answer, self.gateway.call_args.args[0])
        self.assertEqual(self.client.get("/api/me/progress").json(), result["progress"])
        self.assertEqual(result["progress"]["attempts"], 1)

    def test_grammar_hint_failure_keeps_original_result(self):
        body = {"exercise_id": 107, "answer": "If it rain tomorrow, we will stay at home."}
        for bad in ["offline", "{}", '{"mistake":"rain","correction":"snow","reason":"Wrong word."}']:
            self.gateway.return_value = bad
            result = self.client.post("/api/attempts", json=body).json()
            self.assertFalse(result["correct"])
            self.assertIn("rains", result["feedback"])
            review = self.client.post("/api/grammar/feedback", json={"ticket": result["explanation_ticket"]})
            self.assertEqual(review.json(), {"explanation": None})
        with answer_feedback._grammar_slot:
            result = self.client.post("/api/attempts", json=body).json()
            review = self.client.post("/api/grammar/feedback", json={"ticket": result["explanation_ticket"]})
            self.assertEqual(review.json(), {"explanation": None})
        self.assertEqual(self.gateway.call_count, 3)
        self.assertEqual(self.client.get("/api/me/progress").json()["attempts"], 4)

    def test_no_grammar_ticket_for_a_pass_or_other_exercises(self):
        for exercise, answer in [(105, "We were waiting for the train when it started to snow."),
                                 (107, "If it rains tomorrow, we'll stay at home."),
                                 (104, "bussiness"), (106, "c"), (110, "Our destination is London.")]:
            response = self.client.post("/api/attempts", json={"exercise_id": exercise, "answer": answer})
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("explanation_ticket", response.json())
        self.gateway.assert_not_called()

    def test_no_attempt_for_unverified_translations(self):
        body = {"exercise_id": 110, "answer": "The destination for our trip is London."}
        url = "/api/attempts"
        self.assertEqual(self.client.post(url, json=body).status_code, 409)
        body["ai_check"] = True
        self.assertEqual(self.client.post(url, json=dict(body, answer="Лондон")).status_code, 422)
        with answer_feedback._slots, answer_feedback._slots:
            self.assertEqual(self.client.post(url, json=body).status_code, 503)
        self.gateway.assert_not_called()
        self.gateway.side_effect = [answer_feedback.lesson_generation.Unavailable(), "Bad JSON",
                                    '{"verdict":"unsure","hint":""}',
                                    '{"verdict":"meaning_error","hint":"Check the city."}']
        for _ in range(3):
            response = self.client.post(url, json=body)
            self.assertEqual(response.status_code, 503)
            self.assertIn("Try again", response.json()["detail"])
        self.assertEqual(self.client.get("/api/me/progress").json()["attempts"], 0)
        result = self.client.post(url, json=dict(body, answer="We're heading to Paris.")).json()
        self.assertNotIn("explanation_ticket", result)
        self.assertIn("Check the city.", result["feedback"])
        self.assertEqual(result["progress"], {"attempts": 1, "correct": 0, "solved": 0})

    def test_personal_writing_uses_only_the_question_and_counts_threshold(self):
        task = lesson_tasks.normalize(json.loads(SAMPLE.read_text(encoding="utf-8")))["exercises"][-1]
        with self.assertRaises(HTTPException) as error:
            lesson_tasks.check(task, "too short", ai_check=True)
        self.assertEqual(error.exception.status_code, 422)
        self.gateway.assert_not_called()
        for reply, passed in [(PASS, True), (FAIL, False)]:
            self.gateway.return_value = reply
            result = lesson_tasks.check(task, ANSWER, ai_check=True)
            self.assertIs(result["correct"], passed)
            self.assertIs(result["observations"][0]["is_correct"], passed)
            self.assertIn("Grammar 80", result["feedback"])
            prompt, = self.gateway.call_args.args
            self.assertIn(task["passage"], prompt)
            self.assertNotIn(task["solution"], prompt)

    def test_word_count_alone_never_completes_the_task(self):
        body = {"exercise_id": 111, "answer": "word " * 20}
        for extra in ({}, {"ai_check": False}):
            stale = self.client.post("/api/attempts", json={**body, **extra})
            self.assertEqual(stale.status_code, 409)
            self.assertIn("reload", stale.json()["detail"])
        self.gateway.assert_not_called()
        self.assertEqual(self.client.get("/api/me/progress").json()["attempts"], 0)
        self.gateway.return_value = FAIL
        review = self.client.post("/api/attempts", json=dict(body, ai_check=True)).json()
        self.assertFalse(review["correct"])
        self.assertEqual(review["progress"], {"attempts": 1, "correct": 0, "solved": 0})
        self.gateway.assert_called_once()

    def test_failed_checks_are_not_failed_attempts(self):
        def submit(**extra):
            return self.client.post("/api/attempts", json={"exercise_id": 111, "answer": ANSWER,
                                                           "ai_check": True, **extra})
        for change in ({"ai_check": "false"}, {"exercise_id": 101, "answer": "b"}, {"score": 100}):
            self.assertEqual(submit(**change).status_code, 422)
        self.gateway.assert_not_called()
        for reply in ("unavailable", '{"grammar_score":101,"meaning_score":99}', PASS.replace('"Check the verb."', '42')):
            self.gateway.return_value = reply
            response = submit()
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("GigaChat", response.json()["detail"])
            self.assertIn("Try again", response.json()["detail"])
        self.assertEqual(self.client.get("/api/me/progress").json()["attempts"], 0)
        self.gateway.return_value = PASS
        result = submit().json()
        self.assertTrue(result["correct"])
        self.assertIn("Check the verb.", result["feedback"])
        self.assertTrue(result["feedback"].endswith("Passed."))
        self.assertEqual(result["progress"]["attempts"], 1)

    def test_show_up_to_three_separate_tips_for_a_free_answer(self):
        tips = ["", "Use go after didn’t.", "  Try\npast simple.", "Check the article.", "Fourth tip."]
        self.gateway.return_value = json.dumps(dict(grammar_score=40, meaning_score=80, errors=tips))
        result = self.client.post("/api/attempts", json={"exercise_id": 111, "answer": ANSWER,
                                                        "ai_check": True}).json()
        self.assertFalse(result["correct"])
        self.assertIn("Revise your answer", result["feedback"])
        self.assertEqual(result["feedback"].splitlines()[1:-1],
                         ["• Use go after didn’t.", "• Try past simple.", "• Check the article."])
        self.assertEqual(result["progress"]["attempts"], 1)

    @patch("app.speaking.interviews", return_value={13: {"questions": ["What do you read?"]}})
    @patch("app.voice.transcribe", return_value="I read novels.")
    def test_interviews_are_scored_once_and_dictation_is_not_graded(self, transcribe, interviews):
        def send(**params):
            return self.client.post("/api/speaking/transcribe", params=params, content=b"speech",
                                    headers={"Content-Type": "audio/webm"})

        info = dict(variant_id=13, number=1, duration_seconds=10)
        with patch.object(data, "save_activity") as save:
            self.assertEqual(send().json(), {"text": transcribe.return_value})
            self.assertEqual(send(ai_check=True).status_code, 422)
            save.assert_not_called()
            self.assertEqual(send(**info).status_code, 409)
            self.assertEqual(send(**info, ai_check=False).status_code, 409)
            save.assert_not_called()
            self.gateway.assert_not_called()
            save.reset_mock()
            waiting, release = Event(), Event()

            def slow_review(prompt):
                waiting.set()
                if not release.wait(5):
                    raise AssertionError("Transcription waited for the model")
                return PASS

            self.gateway.side_effect = slow_review
            try:
                response = send(**info, ai_check=True).json()
                self.assertEqual(response["text"], transcribe.return_value)
                self.assertTrue(waiting.wait(2))
                self.assertEqual(send().json(), {"text": transcribe.return_value})
                save.assert_not_called()
            finally:
                release.set()
            url = "/api/speaking/feedback"
            body = {"ticket": response["ticket"]}
            with patch.dict(app.dependency_overrides, {current_user: lambda: -1}):
                self.assertEqual(self.client.post(url, json=body).status_code, 404)
            for _ in range(2):
                review = self.client.post(url, json=body).json()
                self.assertIn("70/100", review["feedback"])
            self.gateway.assert_called_once()
            save.assert_called_once()
            self.assertEqual(save.call_args.args[1:], ("speaking", 10, 70, 100))
            prompt, = self.gateway.call_args.args
            self.assertIn("What do you read?", prompt)
            self.assertIn(transcribe.return_value, prompt)
            save.reset_mock()
            self.gateway.side_effect = None
            self.gateway.return_value = "Bad JSON"
            response = send(**info, ai_check=True).json()
            self.assertEqual(response["text"], transcribe.return_value)
            review = self.client.post(url, json={"ticket": response["ticket"]}).json()
            self.assertIn("no score", review["feedback"])
            save.assert_called_once()
            self.assertEqual(save.call_args.args[1:], ("speaking", 10))
