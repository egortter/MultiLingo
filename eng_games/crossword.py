"""Размещение английских слов на общем поле кроссворда."""
from collections import defaultdict
import random

MIN_WORDS = 8
MAX_WORDS = 15
SIDE = 15


def _fits(grid, word, row, col, dr, dc):
    """Число пересечений или 0, если слово создаёт лишние цепочки букв."""
    if (row - dr, col - dc) in grid or (row + len(word) * dr, col + len(word) * dc) in grid:
        return 0
    crossings = 0
    for letter in word:
        if (row, col) in grid:
            # В этой клетке уже должно идти ровно одно поперечное слово.
            if (grid[row, col] != letter or (row - dr, col - dc) in grid
                    or (row + dr, col + dc) in grid):
                return 0
            crossings += 1
        elif (row - dc, col - dr) in grid or (row + dc, col + dr) in grid:
            return 0
        row += dr
        col += dc
    return crossings


def _placements(word, grid, starts, anchors, bounds, rng):
    top, left, bottom, right = bounds
    options = []
    tested = set()
    for index, letter in enumerate(word):
        for r, c, dr, dc in anchors[letter]:
            row, col = r - index * dr, c - index * dc
            pos = row, col, dr, dc
            if (row, col) in starts or pos in tested:
                continue
            tested.add(pos)
            new_bounds = (min(top, row), min(left, col),
                          max(bottom, row + len(word) * dr), max(right, col + len(word) * dc))
            height, width = new_bounds[2] - new_bounds[0], new_bounds[3] - new_bounds[1]
            if height > SIDE or width > SIDE:
                continue
            crossings = _fits(grid, word, *pos)
            if crossings:
                # Предпочитаем компактное поле с несколькими пересечениями.
                score = max(height, width) + height + width - 3 * crossings + rng.random()
                options.append((score, pos, new_bounds))
    return sorted(options)


def _attempt(pool, target, rng):
    # При тупике перебираем другие пересечения. Лимит не даёт уйти в полный
    # перебор для слов, которые нельзя связать на поле такого размера.
    limit = 64 if len(pool) == MIN_WORDS else 20
    remaining = 12000  # Пары одинаковых букв, в том числе в словах с повторами.
    seen = set()
    best, result = (0,), []

    def visit(entries, grid, bounds):
        nonlocal best, result, remaining
        key = frozenset(entries.items())
        if key in seen:
            return
        seen.add(key)
        top, left, bottom, right = bounds
        height, width = bottom - top, right - left
        score = len(entries), -max(height, width), -height * width
        if score > best:
            best = score
            result = [dict(row=r - top, col=c - left, word=w, direction="down" if dr else "across")
                      for w, (r, c, dr, _) in entries.items()]
        if len(entries) == target or len(seen) >= limit:
            return

        # На каждую букву можно поставить поперечное слово, поменяв dr и dc.
        starts = set()
        anchors = defaultdict(list)
        for word, (row, col, dr, dc) in entries.items():
            starts.add((row, col))
            for i, letter in enumerate(word):
                anchors[letter].append((row + i * dr, col + i * dc, dc, dr))
        for word in pool:
            if word in entries:
                continue
            remaining -= sum(len(anchors[ch]) for ch in word)
            if remaining < 0:
                return
            for _, pos, new_bounds in _placements(word, grid, starts, anchors, bounds, rng):
                row, col, dr, dc = pos
                cells = {(row + i * dr, col + i * dc): ch for i, ch in enumerate(word)}
                visit({**entries, word: pos}, {**grid, **cells}, new_bounds)
                if remaining < 0 or len(seen) >= limit or best[0] == target:
                    return

    first = pool[0]
    dr, dc = rng.choice([(0, 1), (1, 0)])
    grid = {(i * dr, i * dc): ch for i, ch in enumerate(first)}
    bounds = (0, 0, 1 + (len(first) - 1) * dr, 1 + (len(first) - 1) * dc)
    visit({first: (0, 0, dr, dc)}, grid, bounds)
    return best, result


def make_layout(words, *, rng=None):
    """Разместить 8–15 разных слов из списка (2–15 букв a–z) либо вернуть [].

    Начальные клетки уникальны и отсортированы сверху вниз, слева направо.
    Нумерация координат от нуля.
    """
    if len(words) < MIN_WORDS:
        return []
    rng = rng or random
    target = len(words) if len(words) <= MAX_WORDS else rng.randint(MIN_WORDS, MAX_WORDS)
    best, result = (0,), []
    for attempt in range(10):
        pool = rng.sample(words, min(len(words), 24))
        if attempt % 2 == 0:
            pool.sort(key=len, reverse=True)
        if len(pool) == MIN_WORDS:
            # При восьми словах обязательно нужно вписать даже самое трудное.
            counts = {w: sum(bool(set(w).intersection(v)) for v in pool) for w in pool}
            pool.sort(key=counts.get)
        score, layout = _attempt(pool, target, rng)
        if score > best:
            best, result = score, layout
        if attempt >= 3 and best[0] == target:
            break
    if len(result) < MIN_WORDS:
        return []
    return sorted(result, key=lambda x: (x["row"], x["col"]))
