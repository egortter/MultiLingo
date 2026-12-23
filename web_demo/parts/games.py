"""Преобразование карточек текущего ученика в данные для игры."""
from pathlib import Path
import math
import random
import re
from tempfile import NamedTemporaryFile
import sys

# При запуске из web_demo соседняя папка eng_games находится за пределами sys.path.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

from eng_games import functionworldblast, start

DEMO = {
    1: (("apple", "яблоко"), ("house", "дом"), ("water", "вода"),
        ("chair", "стул"), ("bread", "хлеб")),
    2: (("journey", "путешествие"), ("station", "станция"), ("passport", "паспорт"),
        ("suitcase", "чемодан"), ("traveller", "путешественник")),
    3: (("achievement", "достижение"), ("opportunity", "возможность"),
        ("imagination", "воображение"), ("environment", "окружающая среда"),
        ("independent", "независимый")),
}


def wordblast_round(cards, level):
    # Один закрытый временный файл на запрос. Формат задаёт функция Егора.
    words = {}
    for card in cards:
        word = (card.get("word") or "").strip().lower()
        clue = " ".join((card.get("translation") or "").replace(";", ",").split())
        if re.fullmatch("[a-z]{1,20}", word) and clue and clue != "-":
            ef = card.get("easy_factor") or 2.5
            words.setdefault(word, (clue, ef if math.isfinite(ef) and ef > 0 else 2.5))

    personal = len(words) >= 5
    with NamedTemporaryFile(mode="w", encoding="utf-8") as source:
        entries = words if personal else {word: (clue, 2.5) for word, clue in DEMO[level]}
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


def snake_round(cards, *, continuing=False):
    """Словарь сайта отдаёт карточки без коэффициента. У них равные шансы."""
    words = {}
    for card in cards:
        word = (card.get("word") or "").strip()
        definition = (card.get("translation") or "").strip() or (card.get("meaning") or "").strip()
        if definition and re.fullmatch(r"[a-zA-Z]{1,10}", word):
            words.setdefault(word.lower(), definition)

    # В main есть make_round_word, в установленной версии ещё и prepare_round.
    pool = [(word, meaning, 2.5) for word, meaning in words.items()]
    if len(pool) < 5:
        examples = random.sample(DEMO[1] + DEMO[2], 5) if continuing else DEMO[1]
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
