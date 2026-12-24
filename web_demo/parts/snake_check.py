"""Проверка хода по выданному полю. Счёт, буквы и исход определяет сервер."""
from collections import OrderedDict
from dataclasses import dataclass, field
import random
from secrets import token_urlsafe
from threading import Lock
from time import monotonic

from eng_games import start
from parts import checking
from parts.games import RoundProgress

# Два свободных ряда между яблоками и пустой проход у стен.
CELLS = [(x, y) for y in (1, 4, 8, 11) for x in (2, 5, 8, 11, 14)]
DIRECTIONS = {"u": (0, -1), "d": (0, 1), "l": (-1, 0), "r": (1, 0)}
START = ((4, 6), (3, 6), (2, 6))
COLS, ROWS = 17, 13
# До десяти букв в следующем слове и три лишних яблока.
MAX_LENGTH = COLS * ROWS - 13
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
    body: tuple
    following: dict | None = None
    finish: tuple | None = None
    progress: RoundProgress = field(default_factory=RoundProgress)


def place(preferred, body):
    """Переносим только перекрытые яблоки. Для повтора ходов нужен тот же порядок."""
    occupied = set(body)
    x, y = body[0]
    nearby = {(x + dx, y + dy) for dx, dy in DIRECTIONS.values()}
    blocked = occupied | nearby
    if blocked.isdisjoint(preferred):
        return list(preferred)

    reserved = set(preferred) - blocked
    free = [cell for cell in CELLS if cell not in blocked and cell not in reserved]
    if len(free) + len(reserved) < len(preferred):
        # Для длинной змейки используем и промежутки между обычными позициями.
        grid = [(i, j) for j in range(ROWS) for i in range(COLS)]
        free.extend(cell for cell in grid if cell not in blocked and cell not in CELLS)
        free.extend(cell for cell in grid if cell in nearby and cell not in occupied)
    replacements = iter(free)
    return [cell if cell in reserved else next(replacements) for cell in preferred]


def issue(user_id, payload):
    with _lock:
        return _issue_locked(user_id, payload, 0, START)


def _issue_locked(user_id, payload, base_score, body):
    boards = []
    for word in payload["words"]:
        word["cells"] = random.sample(CELLS, len(word["bank"]))
        boards.append(({"letters": list(word["word"].lower()), "definition": word.get("definition", "")}, word["cells"], word["bank"]))
    # Для остальных слов точное положение тела узнаем только при проверке ходов.
    payload["words"][0]["cells"] = place(boards[0][1], body)
    token = token_urlsafe(24)
    now = monotonic()
    while _rounds and (len(_rounds) >= MAX_ROUNDS or next(iter(_rounds.values())).expires <= now):
        _rounds.popitem(last=False)
    _rounds[token] = Round(now + TTL, user_id, boards, payload["source"] == "demo", base_score, body)
    return {**payload, "round_id": token}


def check(user_id, round_id, moves, next_words=None, *, save_activity=None):
    with _lock:
        entry = _rounds.get(round_id)
        if entry is None or entry.user_id != user_id or entry.expires <= monotonic():
            return None

    missed = []
    result, body = replay(entry.boards, moves, entry.body, missed=missed)
    result["score"] += entry.base_score
    if save_activity and result["status"] in ("lost", "won"):
        # Один подтверждённый набор, включая проигранный. Учитываем только шаги,
        # без пауз между словами или ожидания сервера (stepMs в snake.js).
        seconds = max(1, round(len(moves) * 0.320))
        entry.progress.record(save_activity, user_id, "minigame_snake", seconds, () if entry.demo else missed)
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
                entry.finish = tuple(body)
                entry.following = _issue_locked(user_id, payload, result["score"], entry.finish)
            following = entry.following
    if entry.finish != tuple(body):
        raise ValueError("This round already continued from a different position")
    return {**result, "next_round": following}


def replay(boards, moves, initial_body, *, missed=None):
    """Каждый символ — фактически сделанный шаг, включая последний при проигрыше."""
    score = 0
    cursor = 0
    body = list(initial_body)
    previous = (body[0][0] - body[1][0], body[0][1] - body[1][1])
    for index, (word, cells, bank) in enumerate(boards):
        apples = dict(zip(place(cells, body), bank))
        collected = []
        while cursor < len(moves):
            dx, dy = DIRECTIONS[moves[cursor]]
            cursor += 1
            if previous == (-dx, -dy):
                raise ValueError("Reverse turn")
            previous = (dx, dy)
            x, y = head = (body[0][0] + dx, body[0][1] + dy)
            reason = None
            if not (0 <= x < COLS and 0 <= y < ROWS):
                reason = "wall"
            elif head in body[:-1]:
                reason = "self"
            elif head in apples:
                letter = apples.pop(head)
                # Правила хода остаются у игры. Слово для Tester восстанавливаем
                # из съеденных яблок, без доверия к тексту или очкам клиента.
                valid = start.is_correct_letter(word, len(collected), letter)
                collected.append(letter)
                if len(collected) == len(word["letters"]):
                    valid = checking.exact(f"snake:{index}", "vocabulary", "".join(collected),
                                           "".join(word["letters"]), normalizer=str.lower) and valid
                if not valid:
                    reason = "letter"
                    if missed is not None and word.get("definition"):
                        missed.append(("".join(word["letters"]), word["definition"]))
                else:
                    score += 1
                    if len(body) == MAX_LENGTH:
                        body.pop()
            else:
                body.pop()

            if reason:
                if cursor != len(moves):
                    raise ValueError("Steps after loss")
                return {"status": "lost", "reason": reason, "score": score}, body
            # Последняя буква тоже добавляет сегмент до смены слова или набора.
            body.insert(0, head)
            if len(collected) == len(word["letters"]):
                if cursor == len(moves):
                    status = "won" if index == len(boards) - 1 else "word"
                    result = {"status": status, "reason": None, "score": score}
                    if status == "word":
                        result["next_cells"] = place(boards[index + 1][1], body)
                    return result, body
                break
    raise ValueError("Incomplete word or steps after victory")
