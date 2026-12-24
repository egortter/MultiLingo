"""Offline checks for source links in the published exercise bank."""
import json
from pathlib import Path
import unittest
from urllib.parse import urlsplit

from parts.textbook_sources import source_link


class SourceLinks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).parent / "parts" / "textbook_tasks.json"
        cls.tasks = {t["id"]: t for t in json.loads(path.read_text(encoding="utf-8"))}

    def test_all_exercises_have_links(self):
        for key, task in self.tasks.items():
            with self.subTest(key=key):
                link = source_link(task)
                self.assertIsNotNone(link)
                target = urlsplit(link["url"])
                self.assertEqual(target.scheme, "https")
                self.assertIn(link["kind"], {"page", "book", "publisher"})
                if link["kind"] == "page":
                    self.assertRegex(target.fragment, r"^page=[1-9][0-9]*$")
                else:
                    self.assertFalse(target.fragment)

    def test_pdf_pages_and_sample_cover(self):
        for key, page in {"a1-01": 35, "b1-16": 123, "b2-03": 33, "c1-05": 14, "c1-01": 2,
                          "c1-08": 10, "c2-07": 15, "c2-01": 12, "c2-08": 23}.items():
            with self.subTest(key=key):
                self.assertTrue(source_link(self.tasks[key])["url"].endswith(f"#page={page}"))

    def test_catalogue_links_do_not_claim_to_open_an_exercise(self):
        self.assertEqual(source_link(self.tasks["ml-12"]), {
            "kind": "publisher", "url": "https://media.prosv.ru/content/item/13447/",
        })
        self.assertEqual(source_link({"reference": "agi-30.1"})["kind"], "book")

    def test_unknown_and_invalid_references_have_no_link(self):
        self.assertIsNone(source_link({}))
        self.assertIsNone(source_link({"reference": "exam-c1-5"}))
        self.assertIsNone(source_link({"reference": "screen-test", "source": "p. 23"}))
        self.assertIsNone(source_link({"reference": "esol-01-1", "source": "https://invalid.test"}))
