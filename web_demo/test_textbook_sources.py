"""Contract checks for the exact editions. Run ops/verify_textbook_exercises.py with the PDFs as well."""
import unittest
from urllib.parse import urlsplit

from parts.textbook_sources import BOOKS, source_link
from parts.textbooks import load_bank


class BookSources(unittest.TestCase):
    def test_page_and_number_for_every_question(self):
        used = set()
        for level, tasks in load_bank().items():
            for row in tasks.values():
                book = BOOKS[row["book"]]
                used.add(row["book"])
                self.assertEqual(row["level"], level)
                link = row["link"]
                self.assertTrue(urlsplit(book["url"]).path.lower().endswith(".pdf"))
                self.assertEqual(link["url"], book["url"] + "#page=" + str(row["pdf_page"]))
                self.assertIn(row["item"], link["label"])
                self.assertIn(book["short"], link["label"])
                self.assertEqual(link["original_choices"], row["original_choices"])
                self.assertTrue(link["author"] and link["title"])
                if book.get("license"):
                    self.assertTrue(link["license_url"].startswith("https://"))
        self.assertEqual(used, set(BOOKS))

    def test_printed_number_is_not_pdf_index(self):
        row = load_bank()["B1"]["spot9-95-8-2"]
        self.assertEqual(row["link"]["label"], "Spotlight 9 · p. 95 · Ex. 8 · No. 2")
        self.assertTrue(row["link"]["url"].endswith("#page=94"))
        self.assertEqual(row["choices"][row["answer"]], "whatever")
        for diff in ({"pdf_page": 0}, {"pdf_page": BOOKS["spot9"]["sheets"] + 1},
                     {"item": " "}, {"original_choices": "false"}):
            with self.assertRaises(ValueError):
                source_link({**row, **diff})
