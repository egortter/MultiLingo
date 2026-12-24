"""Run from the repository root with python3 -B tests/test_crossword_layout.py."""
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eng_games.crossword import make_layout


class CrosswordLayoutTest(unittest.TestCase):
    def assert_grid(self, words, entries):
        self.assertTrue(8 <= len(entries) <= 15)
        self.assertEqual(len({entry["word"] for entry in entries}), len(entries))
        starts = [(entry["row"], entry["col"]) for entry in entries]
        self.assertEqual(starts, sorted(set(starts)))
        self.assertEqual(min(r for r, _ in starts), 0)
        self.assertEqual(min(c for _, c in starts), 0)

        grid = {}
        edges = set()
        for entry in entries:
            self.assertIn(entry["word"], words)
            self.assertIn(entry["direction"], ("across", "down"))
            row, col = entry["row"], entry["col"]
            dr, dc = (0, 1) if entry["direction"] == "across" else (1, 0)
            for i, letter in enumerate(entry["word"]):
                cell = row + i * dr, col + i * dc
                self.assertTrue(all(0 <= n < 15 for n in cell))
                self.assertEqual(grid.setdefault(cell, letter), letter)
                if i:
                    edge = ((cell[0] - dr, cell[1] - dc), cell)
                    self.assertNotIn(edge, edges)
                    edges.add(edge)

        # Каждая пара соседних букв принадлежит одному из слов.
        adjacent = {((r, c), neighbor) for r, c in grid
                    for neighbor in ((r + 1, c), (r, c + 1)) if neighbor in grid}
        self.assertEqual(adjacent, edges)
        # От первой буквы можно дойти до любой другой по клеткам слов.
        reached = {starts[0]}
        while True:
            expanded = reached | {b for a, b in edges if a in reached} | {a for a, b in edges if b in reached}
            if expanded == reached:
                break
            reached = expanded
        self.assertEqual(reached, set(grid))

    def test_small_pool_uses_all_eight_words(self):
        words = "door window lamp chair table kitchen bedroom garden".split()
        for seed in range(10):
            layout = make_layout(words, rng=random.Random(seed))
            self.assert_grid(words, layout)
            self.assertCountEqual([e["word"] for e in layout], words)

    def test_rounds_have_variable_size_and_valid_crossings(self):
        words = ("apple bread lemon glass cloud chair work school pencil house water tiger "
                 "river schoolbag teacher travel station platform traveller train ticket").split()
        sizes = set()
        for seed in range(20):
            layout = make_layout(words, rng=random.Random(seed))
            self.assert_grid(words, layout)
            sizes.add(len(layout))
        self.assertIn(8, sizes)
        self.assertIn(15, sizes)

    def test_no_partial_or_disconnected_board(self):
        self.assertEqual(make_layout("apple bread lemon glass cloud chair work".split()), [])
        self.assertEqual(make_layout("aa bb cc dd ee ff gg hh".split()), [])


if __name__ == "__main__":
    unittest.main()
