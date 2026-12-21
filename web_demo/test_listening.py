"""Проверки аудирования. Оригинальные MP3 и ключи остаются в eng_1_9."""
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app
from parts import listening
from parts.listening_bank import ROOT, load_bank


class ListeningAvailability(unittest.TestCase):
    def test_missing_bank_does_not_break_lesson(self):
        listening._bank.cache_clear()
        with patch.object(listening, "load_bank", return_value={}), TestClient(app) as client:
            self.assertEqual(client.get("/api/listening").status_code, 503)
            self.assertEqual(client.get("/api/lesson").status_code, 200)


@unittest.skipUnless(ROOT.is_dir(), "Добавь eng_1_9 для проверки материалов")
class ListeningApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = load_bank()

    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_catalog_and_page(self):
        page = self.client.get("/listening.html")
        self.assertIn("src/listening.js", page.text)
        self.assertIn("listening.html", self.client.get("/").text)
        items = self.client.get("/api/listening").json()
        self.assertEqual([x["id"] for x in items], list(self.bank))
        for item in items:
            self.assertEqual(set(item), {"id", "block", "number", "instruction", "statements", "questions"})
            self.assertEqual(item["instruction"], self.bank[item["id"]].instruction)
            for question in item["questions"]:
                self.assertEqual(set(question), {"text", "options"})

    def test_all_recordings_seek_and_keys(self):
        for key, exercise in self.bank.items():
            with self.subTest(key=key):
                url = "/api/listening/" + key
                res = self.client.get(url + "/recording", headers={"Range": "bytes=32-63"})
                self.assertEqual(res.status_code, 206)
                self.assertEqual(res.headers["content-type"], "audio/mpeg")
                with exercise.audio.open("rb") as f:
                    self.assertEqual(res.content, f.read(64)[32:])
                expected = list(exercise.answers)
                checked = self.client.post(url + "/check", json={"answers": expected})
                self.assertEqual(checked.json(), {"score": len(expected), "total": len(expected),
                                                  "correct": expected})
                wrong = expected.copy()
                if exercise.block == "1":
                    wrong[0] = next(i for i in range(1, 8) if i not in wrong)
                else:
                    wrong[0] = wrong[0] % 3 + 1
                result = self.client.post(url + "/check", json={"answers": wrong})
                self.assertEqual(result.json()["score"], len(wrong) - 1)
                self.assertEqual(result.headers["cache-control"], "no-store")

    def test_invalid_submissions_and_private_files(self):
        first = next(key for key in self.bank if key.startswith("1-"))
        dialog = next(key for key in self.bank if key.startswith("2-"))
        for key, answers in [(first, [1] * 6), (first, list(range(6))), (first, list(range(1, 8))),
                             (dialog, [1] * 6), (dialog, [4] * 7), (dialog, [True] * 7),
                             (dialog, ["1"] * 7)]:
            res = self.client.post(f"/api/listening/{key}/check", json={"answers": answers})
            self.assertEqual(res.status_code, 422)
        for url in ("/eng_1_9/task_1/4912_ans.txt", "/api/listening/4912_ans.txt/recording",
                    "/api/listening/x/recording", "/api/listening/1-4912/voice/answer"):
            self.assertEqual(self.client.get(url).status_code, 404)

    @patch("parts.listening.voice.synthesize", return_value=b"RIFF")
    def test_only_exercise_lines_can_be_spoken(self, synthesize):
        for block, line in [("1", "s7"), ("2", "s1"), ("3-9", "q7"), ("3-9", "q9-3")]:
            key = next(k for k, item in self.bank.items() if item.block == block)
            url = f"/api/listening/{key}/voice/"
            response = self.client.get(url + line + "?text=unrelated")
            self.assertEqual(response.headers["content-type"], "audio/wav")
            self.assertNotEqual(synthesize.call_args.args[0], "unrelated")
            self.assertEqual(self.client.get(url + "s99").status_code, 404)
        self.assertEqual(synthesize.call_count, 4)
        synthesize.side_effect = RuntimeError()
        self.assertEqual(self.client.get(url + "q3").status_code, 503)
        self.assertEqual(self.client.head(f"/api/listening/{key}/recording").status_code, 200)

    @unittest.skipUnless(os.environ.get("MULTILINGO_TEST_AUDIO") == "1", "Проверка с моделью выключена")
    def test_andrey_voice(self):
        for block, line in [("1", "s1"), ("2", "s2"), ("3-9", "q3"), ("3-9", "q3-1")]:
            key = next(k for k, item in self.bank.items() if item.block == block)
            result = self.client.get(f"/api/listening/{key}/voice/{line}")
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.content[:4], b"RIFF")
            self.assertEqual(result.content[8:12], b"WAVE")
            self.assertGreater(len(result.content), 1024)
