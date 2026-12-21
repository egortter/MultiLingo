"""Проверки интервью без загрузки голосовых моделей."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app
from parts.speaking import load_interviews

BANK = Path(__file__).resolve().parents[1] / "Audio" / "Speaking" / "task_41"
API = "/api/speaking/interviews"


class InterviewTests(unittest.TestCase):
    def setUp(self):
        self.student = TestClient(app)
        self.addCleanup(self.student.close)

    def test_speaking_always_opens_interviews(self):
        for path in ("/speaking.html", "/speaking.html?mode=london"):
            html = self.student.get(path).text
            self.assertIn('id="interview"', html)
            self.assertNotIn('id="london"', html)
            self.assertNotIn('id="demo"', html)
        self.assertIn('href="speaking.html"', self.student.get("/lesson.html").text)
        self.assertNotIn("mode=london", self.student.get("/src/speaking.js").text)

    def test_questions_match_every_source_file(self):
        files = list(BANK.glob("*_*.txt"))
        self.assertTrue(files)
        response = self.student.get(API)
        self.assertEqual(response.status_code, 200)
        interviews = response.json()
        self.assertIsInstance(interviews, list)
        self.assertCountEqual([row["id"] for row in interviews],
                              {int(path.stem.split("_")[0]) for path in files})
        for row in interviews:
            self.assertTrue(row["title"].strip())
            self.assertEqual(len(row["questions"]), 5)
            for number, question in enumerate(row["questions"], 1):
                source = BANK / f"{row['id']}_{number}.txt"
                with self.subTest(file=source.name):
                    line = source.read_text(encoding="utf-8").splitlines()[-1]
                    original = line.removeprefix("Interviewer: ").replace("\u2060", "")
                    self.assertEqual(question, " ".join(original.split()))

    def test_new_interview_requires_five_valid_questions(self):
        with TemporaryDirectory() as folder:
            bank = Path(folder)
            for n in (4, 2, 1, 3):
                (bank / f"98765_{n}.txt").write_text(
                    f"Task 3.\n\nInterviewer: Question {n}?", encoding="utf-8")
            self.assertEqual(load_interviews(bank), {})
            last = bank / "98765_5.txt"
            last.write_text("Task 3.\n\nNo interviewer?", encoding="utf-8")
            self.assertEqual(load_interviews(bank), {})
            last.write_text("Task 3.\n\nInterviewer: Tea\u00a0or\u202fcoffee? Why?",
                            encoding="utf-8")
            row = load_interviews(bank)[98765]
            self.assertTrue(row["title"].strip())
            self.assertEqual(row["questions"], [
                "Question 1?", "Question 2?", "Question 3?", "Question 4?", "Tea or coffee? Why?"
            ])

    @patch("app.voice.synthesize", return_value=b"RIFF-test-WAVE")
    def test_audio_reads_one_complete_question(self, synthesize):
        for variant, number, expected in [
            (10723, 1, "What region of Russia do you live in? Are there any prominent sports teams there?"),
            (10723, 4, "What kind of sports is your favorite? Why?"),
            (10734, 5, "How would you like to spend your summer holidays in ten years?"),
            (15451, 5, "How do your weekend meals differ from your weekday meals?"),
        ]:
            with self.subTest(variant=variant, number=number):
                response = self.student.get(f"{API}/{variant}/audio/{number}")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers["content-type"], "audio/wav")
                self.assertEqual(response.content, synthesize.return_value)
                synthesize.assert_called_once_with(expected)
                synthesize.reset_mock()

    @patch("app.voice.synthesize")
    def test_unknown_question_is_not_spoken(self, synthesize):
        for variant, number in [(0, 1), (10723, 0), (10723, -1), (10723, 6)]:
            response = self.student.get(f"{API}/{variant}/audio/{number}")
            self.assertEqual(response.status_code, 404)
        synthesize.assert_not_called()

    @patch("app.voice.synthesize", side_effect=RuntimeError())
    def test_interviews_stay_available_without_voice(self, synthesize):
        self.assertEqual(self.student.get(f"{API}/10723/audio/1").status_code, 503)
        self.assertEqual(self.student.get(API).status_code, 200)
