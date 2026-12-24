"""Преобразование карточек текущего ученика в данные для игры."""
from collections import OrderedDict
from pathlib import Path
import math
import random
import re
from secrets import token_urlsafe
from tempfile import NamedTemporaryFile
from threading import Lock
from time import monotonic
import sys

# При запуске из web_demo соседняя папка eng_games находится за пределами sys.path.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

from eng_games import crossword, functionworldblast, start
from parts import checking
from parts.travel_words import WORDS as TRAVEL_WORDS

DEMO = {
    1: (("apple", "яблоко"), ("house", "дом"), ("water", "вода"),
        ("chair", "стул"), ("bread", "хлеб"), ("cloud", "облако"),
        ("tiger", "тигр"), ("lemon", "лимон"), ("glass", "стакан"), ("river", "река")),
    2: (("journey", "путешествие"), ("station", "станция"), ("passport", "паспорт"),
        ("suitcase", "чемодан"), ("traveller", "путешественник"), ("airport", "аэропорт"),
        ("platform", "платформа"), ("luggage", "багаж"), ("arrival", "прибытие"), ("departure", "отправление")),
    3: (("achievement", "достижение"), ("opportunity", "возможность"),
        ("imagination", "воображение"), ("environment", "окружающая среда"),
        ("independent", "независимый"), ("responsibility", "ответственность"),
        ("contribution", "вклад"), ("development", "развитие"),
        ("inspiration", "вдохновение"), ("conversation", "разговор")),
}


class InsufficientWords(Exception):
    pass


def _demo_words(hidden, *, level=None, continuing=False):
    # Первые пять слов привычные, остальные заменяют скрытые на том же уровне.
    pool = DEMO[1] + DEMO[2] if level is None else DEMO[level]
    allowed = [pair for pair in pool if pair[0] not in hidden]
    if len(allowed) < 5:
        raise InsufficientWords
    return random.sample(allowed, 5) if continuing else allowed[:5]


class RoundProgress:
    """Повтор проверки после обрыва связи не создаёт ещё одну попытку."""

    def __init__(self):
        self.lock = Lock()
        self.saved = False

    def record(self, save_activity, user_id, kind, seconds, missed=()):
        with self.lock:
            if not self.saved:
                # Keep only server-issued targets. One observation per difficult word.
                observations = [
                    {"item_type": "word", "key": word, "display": translation.strip()[:300],
                     "is_correct": False}
                    for word, translation in dict(missed).items()
                ]
                if observations:
                    save_activity(user_id, kind, seconds, observations=observations)
                else:
                    save_activity(user_id, kind, seconds)
                self.saved = True


# Как в «Змейке», храним в процессе только ограниченное число свежих наборов.
_blast_rounds = OrderedDict()
_blast_lock = Lock()
BLAST_TTL = 30 * 60
MAX_BLAST_ROUNDS = 512


def issue_wordblast(user_id, cards, level, *, hidden=frozenset()):
    payload = wordblast_round(cards, level, hidden=hidden)
    letters = "".join(word["letter"] for word in payload["words"])
    token = token_urlsafe(24)
    with _blast_lock:
        now = monotonic()
        while _blast_rounds and (len(_blast_rounds) >= MAX_BLAST_ROUNDS
                                 or next(iter(_blast_rounds.values()))[0] <= now - BLAST_TTL):
            _blast_rounds.popitem(last=False)
        targets = tuple((w["en"], w["ru"]) for w in payload["words"]) if payload["source"] == "personal" else ()
        _blast_rounds[user_id, token] = (now, letters, RoundProgress(), targets)
    return {**payload, "round_id": token}


def finish_wordblast(user_id, token, letters, seconds, save_activity, *, first_letters=None):
    with _blast_lock:
        entry = _blast_rounds.get((user_id, token))
    if not entry:
        return False
    issued, expected, progress, targets = entry
    elapsed = monotonic() - issued
    if elapsed >= BLAST_TTL:
        return False
    if not checking.exact("wordblast", "vocabulary", letters, expected, normalizer=str):
        raise ValueError("Wrong letters")
    # Клиент исключает скрытую вкладку. На сервере ограничиваем время возрастом набора.
    # Older pages submit only the final answer. Never infer earlier errors.
    first = first_letters or expected
    if any(ch not in expected for ch in first):
        raise ValueError("Unknown tile")
    missed = [pair for i, pair in enumerate(targets) if first[i] != expected[i]]
    progress.record(save_activity, user_id, "minigame_wordblast", min(seconds, math.ceil(elapsed)), missed)
    return True


def wordblast_round(cards, level, *, hidden=frozenset()):
    # Один закрытый временный файл на запрос. Формат задаёт функция Егора.
    words = {}
    for card in cards:
        word = (card.get("word") or "").strip().lower()
        clue = " ".join((card.get("translation") or "").replace(";", ",").split())
        if word not in hidden and re.fullmatch("[a-z]{1,20}", word) and clue and clue != "-":
            ef = card.get("easy_factor") or 2.5
            words.setdefault(word, (clue, ef if math.isfinite(ef) and ef > 0 else 2.5))

    personal = len(words) >= 5
    with NamedTemporaryFile(mode="w", encoding="utf-8") as source:
        entries = words if personal else {word: (clue, 2.5) for word, clue in _demo_words(hidden, level=level)}
        for word, (clue, factor) in entries.items():
            source.write(f"{word};{factor};{clue}\n")
        source.flush()
        picked = functionworldblast.get_words_for_wordblast(source.name, level_id=level, count=5)
    if not picked or len(picked) != 5:
        raise RuntimeError("Incomplete word round")
    rules = functionworldblast.LEVELS[level]
    return {
        "source": "personal" if personal else "demo", "available": len(words),
        "win": rules["win"], "lose": rules["lose"],
        "words": [{k: entry[k] for k in ("en", "ru", "idx", "letter")} for entry in picked],
    }


def snake_round(cards, *, continuing=False, hidden=frozenset()):
    """Словарь сайта отдаёт карточки без коэффициента. У них равные шансы."""
    words = {}
    for card in cards:
        word = (card.get("word") or "").strip()
        definition = (card.get("translation") or "").strip()
        if definition in ("", "-"):
            definition = (card.get("meaning") or "").strip()
        if definition not in ("", "-") and word.lower() not in hidden and re.fullmatch(r"[a-zA-Z]{1,10}", word):
            words.setdefault(word.lower(), definition)

    # В main есть make_round_word, в установленной версии ещё и prepare_round.
    pool = [(word, meaning, 2.5) for word, meaning in words.items()]
    if len(pool) < 5:
        examples = _demo_words(hidden, continuing=continuing)
        selected = [start.make_round_word(word, clue, 2.5) for word, clue in examples]
    elif hasattr(start, "prepare_round"):
        selected = start.prepare_round(pool)
    else:
        selected = [start.make_round_word(*card) for card in random.sample(pool, 5)]
    source = "personal" if len(pool) >= 5 else "demo"
    return {
        "source": source,
        "available": len(words),
        "words": [{key: entry[key] for key in ("word", "definition", "bank")} for entry in selected],
    }


def crossword_round(cards, *, hidden=frozenset()):
    """Связываем личные слова, не смешивая их с пробными карточками."""
    pool = {}
    for card in cards:
        word = (card.get("word") or "").strip().lower()
        definition = (card.get("meaning") or "").strip()
        translation = (card.get("translation") or "").strip()
        if (word not in hidden and re.fullmatch(r"[a-z]{2,15}", word)
                and definition not in ("", "-") and translation not in ("", "-")):
            pool.setdefault(word, (definition, translation))

    available = len(pool)
    layout = crossword.make_layout(list(pool))
    source = "personal" if layout else "demo"
    if not layout:
        pool = {word: (meaning, translation)
                for word, (translation, meaning, _) in TRAVEL_WORDS.items() if word not in hidden}
        layout = crossword.make_layout(list(pool))
        if not layout:
            raise InsufficientWords

    return {
        "source": source, "available": available,
        "words": [
            {**entry, "number": index, "definition": pool[entry["word"]][0],
             "translation": pool[entry["word"]][1]}
            for index, entry in enumerate(layout, 1)
        ],
    }


def get_round(user_id):
    """Совместимость с предыдущей версией страницы игр."""
    return {
        "pairs": [
            {"masked": "sta_ion", "meaning": "вокзал"},
            {"masked": "ti_ket", "meaning": "билет"},
            {"masked": "bri_ge", "meaning": "мост"},
            {"masked": "st_eet", "meaning": "улица"},
            {"masked": "mus_um", "meaning": "музей"},
        ],
        "letters": ["r", "d", "t", "e", "c"],
        "clue": "A small, furry pet that says “meow”.",
    }
