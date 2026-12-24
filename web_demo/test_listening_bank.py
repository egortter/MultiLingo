"""Проверки разбора файлов аудирования без загрузки голосовых моделей."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from parts.listening_bank import ROOT, load_bank


class ListeningBankTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def add(self, folder, number, text, key):
        path = self.root / folder
        path.mkdir(exist_ok=True)
        (path / f"head_{folder}.txt").write_text("\ufeffИнструкция", encoding="utf-8")
        (path / f"{number}.txt").write_text(text, encoding="utf-8")
        (path / f"{number}_ans.txt").write_text(key, encoding="utf-8")
        (path / f"{number}.mp3").write_bytes(b"test")

    def test_numeric_order_and_matching(self):
        self.assertEqual(load_bank(self.root), {})
        text = "\n\n".join(f"{n}.\u202f\u202fOption {n}" for n in range(1, 8))
        for number in ("102", "45"):
            self.add("task_1", number, text, "712345\n")
        bank = load_bank(self.root)
        self.assertEqual(list(bank), ["1-45", "1-102"])
        row = bank["1-45"]
        self.assertEqual(row.instruction, "Инструкция")
        self.assertEqual(row.audio, self.root / "task_1/45.mp3")
        self.assertEqual(row.statements[-1], "Option 7")
        self.assertEqual(row.answers, (7, 1, 2, 3, 4, 5))
        self.assertFalse(row.questions)

    def test_dialogue_labels_and_trailing_note(self):
        for number, mark in enumerate((")", "."), 1):
            text = "\n".join(f"{letter}{mark} A school-\u2060leaving exam." for letter in "ABCDEFG")
            self.add("task_2", number, text + "\n\xa0\nЗапишите в ответ цифры", "1132322")
        for row in load_bank(self.root).values():
            self.assertEqual(row.statements, ("A school-leaving exam.",) * 7)
            self.assertEqual(row.answers, (1, 1, 3, 2, 3, 2, 2))

    def test_report_and_bad_separator(self):
        text = "\n---\n".join(f"Question {n}?\n\n1. One\n2. Two\n3. Three" for n in range(3, 10))
        self.add("tasks_3_9", 42, text, "\n---\n".join("1231232"))
        row = load_bank(self.root)["3-9-42"]
        self.assertFalse(row.statements)
        self.assertEqual(row.questions[-1].text, "Question 9?")
        self.assertEqual(row.questions[0].options, ("One", "Two", "Three"))
        self.assertEqual(row.answers, (1, 2, 3, 1, 2, 3, 2))
        self.add("tasks_3_9", 42, text.replace("---", "--", 1), "\n---\n".join("1231232"))
        with self.assertRaises(ValueError):
            load_bank(self.root)

    def test_invalid_key_labels_or_audio(self):
        text = "\n".join(f"{n}. Option" for n in range(1, 8))
        for bad_key in ("112345", "123458", "12345"):
            self.add("task_1", 1, text, bad_key)
            with self.assertRaises(ValueError):
                load_bank(self.root)
        self.add("task_1", 1, text.replace("7.", "6."), "123456")
        with self.assertRaises(ValueError):
            load_bank(self.root)
        self.add("task_1", 1, text, "123456")
        (self.root / "task_1/1.mp3").unlink()
        with self.assertRaises(ValueError):
            load_bank(self.root)

    @unittest.skipUnless(ROOT.is_dir(), "Файлы eng_1_9 не скачаны")
    def test_real_collections(self):
        bank = load_bank()
        self.assertEqual(len(bank), len(list(ROOT.glob("*/*.mp3"))))
        for block in ("1", "2", "3-9"):
            rows = [row for row in bank.values() if row.block == block]
            self.assertGreaterEqual(len(rows), 9)
            for row in rows:
                self.assertEqual(len(row.answers), 6 if block == "1" else 7)
                self.assertEqual(len(row.statements or row.questions), 7)
