"""Проверка хода по выданному полю. Счёт, буквы и исход определяет сервер."""
from collections import OrderedDict
from dataclasses import dataclass
import random
from secrets import token_urlsafe
from threading import Lock
from time import monotonic

from eng_games import start

# Два свободных ряда между яблоками и пустой проход у стен.
CELLS = [(x, y) for y in (1, 4, 8, 11) for x in (2, 5, 8, 11, 14)]
DIRECTIONS = {"u": (0, -1), "d": (0, 1), "l": (-1, 0), "r": (1, 0)}
TTL = 30 * 60
MAX_ROUNDS = 512

# Один процесс Uvicorn. Перезапуск сбрасывает только незавершённые партии.
_rounds = OrderedDict()
_lock = Lock()


@dataclass
class Round:
    expires: float
    user_id: int
    boards: list
    demo: bool
    base_score: int
    following: dict | None = None


def issue(user_id, payload):
    with _lock:
        return _issue_locked(user_id, payload, 0)


def _issue_locked(user_id, payload, base_score):
    boards = []
    for word in payload["words"]:
        word["cells"] = random.sample(CELLS, len(word["bank"]))
        apples = dict(zip(word["cells"], word["bank"]))
        boards.append(({"letters": list(word["word"].lower())}, apples))
    token = token_urlsafe(24)
    now = monotonic()
    while _rounds and (len(_rounds) >= MAX_ROUNDS or next(iter(_rounds.values())).expires <= now):
        _rounds.popitem(last=False)
    _rounds[token] = Round(now + TTL, user_id, boards, payload["source"] == "demo", base_score)
    return {**payload, "round_id": token}


def check(user_id, round_id, moves, next_words=None):
    with _lock:
        entry = _rounds.get(round_id)
        if entry is None or entry.user_id != user_id or entry.expires <= monotonic():
            return None

    result = replay(entry.boards, moves)
    result["score"] += entry.base_score
    if next_words is None or result["status"] != "won":
        return result

    # Повтор при обрыве связи выдаёт тот же набор и не удваивает очки.
    with _lock:
        following = entry.following
    if following is None:
        payload = next_words(entry.demo)  # Чтение словаря вне общей блокировки.
        words = payload["words"]
        last = "".join(entry.boards[-1][0]["letters"])
        if words[0]["word"].lower() == last:
            words[0], words[1] = words[1], words[0]
        with _lock:
            if _rounds.get(round_id) is not entry or entry.expires <= monotonic():
                return None
            if entry.following is None:
                entry.following = _issue_locked(user_id, payload, result["score"])
            following = entry.following
    return {**result, "next_round": following}


def replay(boards, moves):
    """Каждый символ — фактически сделанный шаг, включая последний при проигрыше."""
    score = 0
    cursor = 0
    for index, (word, initial) in enumerate(boards):
        apples = initial.copy()
        body = [(4, 6), (3, 6), (2, 6)]
        previous = (1, 0)
        step = 0
        while cursor < len(moves):
            dx, dy = DIRECTIONS[moves[cursor]]
            cursor += 1
            if previous == (-dx, -dy):
                raise ValueError("Reverse turn")
            previous = (dx, dy)
            x, y = head = (body[0][0] + dx, body[0][1] + dy)
            reason = None
            if not (0 <= x < 17 and 0 <= y < 13):
                reason = "wall"
            elif head in body[:-1]:
                reason = "self"
            elif head in apples:
                if not start.is_correct_letter(word, step, apples.pop(head)):
                    reason = "letter"
                else:
                    score += 1
                    step += 1
            else:
                body.pop()

            if reason:
                if cursor != len(moves):
                    raise ValueError("Steps after loss")
                return {"status": "lost", "reason": reason, "score": score}
            if step == len(word["letters"]):
                if cursor == len(moves):
                    status = "won" if index == len(boards) - 1 else "word"
                    return {"status": status, "reason": None, "score": score}
                break  # У следующего слова своё поле и исходная длина змейки.
            body.insert(0, head)
    raise ValueError("Incomplete word or steps after victory")
