"""Offline checks for the exact student PDFs and separate related reading."""
from pathlib import Path
import unittest
from urllib.parse import urlsplit

from parts.textbooks import load_bank
from parts.textbook_sources import source_link, PER_PAGE


class SourceLinks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = load_bank()
        cls.tasks = {k: t for tasks in cls.bank.values() for k, t in tasks.items()}

    def test_each_exercise_has_a_workbook_page(self):
        for level, tasks in self.bank.items():
            pdf = Path(__file__).parent / "static" / f"workbook-{level}.pdf"
            data = pdf.read_bytes()
            self.assertTrue(data.startswith(b"%PDF-"))
            for number, task in enumerate(tasks.values(), 1):
                with self.subTest(key=task["id"]):
                    page = 1 + (number - 1) // PER_PAGE
                    self.assertEqual(task["workbook"], {
                        "url": f"/{pdf.name}#page={page}", "number": number, "page": page})
                    self.assertNotIn("intro", task)
                    # Every printed exercise links back to its corresponding question.
                    self.assertTrue(f"exercise={task['id']})".encode() in data, task["id"])

    def test_related_reading_is_a_pdf_or_a_local_copy(self):
        for key, task in self.tasks.items():
            with self.subTest(key=key):
                link = source_link(task)
                if task["source"] == "MultiLingo":
                    self.assertIsNone(link)
                elif task["reference"].startswith("spot9-"):
                    self.assertEqual(link["kind"], "local")
                    self.assertNotIn("url", link)
                else:
                    self.assertEqual(link["kind"], "page")
                    target = urlsplit(link["url"])
                    self.assertEqual(target.scheme, "https")
                    self.assertTrue(target.path.endswith(".pdf"))
                    self.assertRegex(target.fragment, r"^page=[1-9][0-9]*$")

    def test_pdf_pages_and_sample_cover(self):
        for key, page in {"a1-01": 35, "b1-16": 123, "b2-03": 33, "c1-05": 14, "c1-01": 2,
                          "c1-08": 10, "c2-07": 15, "c2-01": 12, "c2-08": 23}.items():
            with self.subTest(key=key):
                self.assertTrue(source_link(self.tasks[key])["url"].endswith(f"#page={page}"))

    def test_repair_shop_is_not_the_exercise_in_spotlight(self):
        task = self.tasks["b1-13"]
        self.assertIn("suitcase", task["question"])
        self.assertEqual(task["workbook"], {
            "url": "/workbook-B1.pdf#page=4", "number": 13, "page": 4})
        self.assertEqual(source_link(task), {"kind": "local", "page": 94, "printed": 95})

    def test_unknown_and_invalid_references_have_no_link(self):
        for ref in ("", "agi-30.1", "spot9-x", "exam-c1-5", "screen-test", "esol-01-1"):
            self.assertIsNone(source_link({"reference": ref, "source": "https://invalid.test"}))
        self.assertIsNone(source_link({"reference": "screen-test", "source": "p. 23"}))
