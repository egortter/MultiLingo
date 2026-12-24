import random
import sqlite3
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import bank


class TestBank(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.refs, cls.tasks = bank.load()

    def test_inventory(self):
        self.assertEqual(len({r["id"] for r in self.refs}), len(self.refs))
        self.assertEqual(len({r["skill_id"] for r in self.refs}), 47)
        self.assertEqual(Counter(r["estimated_level"] for r in self.refs),
                         {"A1": 2, "A2": 19, "B1": 111, "B2": 21})
        for row in self.refs:
            self.assertTrue(all(row.values()))
            self.assertEqual(row["status"], "reference")
            self.assertIn(int(row["module"]), range(1, 9))
            page = int(row["pdf_page"])
            offset = {"Grammar in Use": 1, "Grammar Check": 2}[row["section"]]
            self.assertEqual(int(row["book_page"]), page + offset)
            for part in row["theory_pdf"].split("-"):
                self.assertIn(int(part), range(8, 188))
                self.assertNotIn(int(part), range(152, 156))

    def test_practice_links_and_keys(self):
        refs = {r["id"]: r for r in self.refs}
        self.assertEqual(len(self.tasks), 18)
        self.assertEqual(len({t["id"] for t in self.tasks}), len(self.tasks))
        for t in self.tasks:
            self.assertEqual(t["status"], "draft")
            for key in ("skill_id", "estimated_level"):
                self.assertEqual(t[key], refs[t["reference"]][key])
            self.assertEqual(len(t["choices"]), 3)
            self.assertEqual(len(set(t["choices"])), 3)
            self.assertIn(t["answer"], range(3))
            self.assertTrue(t["question"] and t["hint"] and t["why"] and t["passage"])

    def test_specific_lesson(self):
        skill = "present_perfect_already_yet"
        ref, = bank.pick(self.refs, "B1", skill=skill, mode="reference", count=4)
        self.assertEqual((ref["book_page"], ref["exercise"], ref["theory_pdf"]), ("15", "8", "167-168"))
        chosen = bank.pick(self.tasks, "B1", skill=skill, mode="draft", count=3, exclude=["ml-08"])
        self.assertEqual([r["id"] for r in chosen], ["ml-09"])

    def test_no_repeats_and_no_level_substitution(self):
        candidates = self.refs + self.refs
        batch = bank.pick(candidates, "B1", mode="reference", count=150, rng=random.Random(24))
        self.assertEqual(len(batch), 111)
        self.assertEqual(len({r["id"] for r in batch}), 111)
        self.assertEqual(bank.pick(candidates, "B1", mode="reference", exclude=[r["id"] for r in batch]), [])
        for level in ("C1", "C2"):
            self.assertFalse(bank.pick(self.refs, level, mode="reference"))
        self.assertFalse(bank.pick(self.tasks, "A1", skill="wishes", mode="draft"))

    def test_review_and_permission_required(self):
        for level in bank.LEVELS:
            self.assertEqual(bank.pick(self.refs + self.tasks, level), [])
        sample = dict(self.tasks[0], status="approved")
        self.assertFalse(bank.pick([dict(sample, reuse="original")], "A1"))
        self.assertFalse(bank.pick([dict(sample, reviewed_level="A1")], "A1"))
        checked = dict(sample, reviewed_level="A2", reuse="original")
        self.assertFalse(bank.pick([checked], "A1"))
        self.assertEqual(bank.pick([checked], "A2"), [checked])

    def test_invalid_input(self):
        for opts in ({"level": "C3"}, {"level": "B1", "count": 0}, {"level": "B1", "mode": "bad"}):
            with self.assertRaises(ValueError):
                bank.pick(self.tasks, **opts)

    def test_local_search(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "test file.sqlite3"
            con = sqlite3.connect(db)
            try:
                con.execute("CREATE VIRTUAL TABLE page_search USING fts5(pdf_page, printed, section, body)")
                con.executemany("INSERT INTO page_search VALUES(?,?,?,?)", [
                    (4, "4", "Введение", "Present Perfect"),
                    (168, "GR3", "Справочник", "Present Perfect. Пример употребления."),
                ])
                con.commit()
            finally:
                con.close()
            self.assertEqual(bank.search(db, "present perfect", 1)[0][:2], (168, "GR3"))
            self.assertEqual(bank.search(db, "пример", 1)[0][0], 168)
            self.assertFalse(bank.search(db, "???", 1))


if __name__ == "__main__":
    unittest.main()
