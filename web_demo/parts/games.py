"""Преобразование карточек текущего ученика в данные для игры."""
from pathlib import Path
import re
import sys

# При запуске из web_demo соседняя папка eng_games находится за пределами sys.path.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

from eng_games import start


def snake_round(cards):
    """Словарь сайта отдаёт карточки без коэффициента. У них равные шансы."""
    words = {}
    for card in cards:
        word = (card.get("word") or "").strip()
        definition = (card.get("translation") or "").strip() or (card.get("meaning") or "").strip()
        if definition and re.fullmatch(r"[a-zA-Z]{1,10}", word):
            words.setdefault(word.lower(), definition)

    selected = start.prepare_round([(word, meaning, 2.5) for word, meaning in words.items()])
    source = "personal" if selected else "demo"
    if not selected:
        selected = [start.make_round_word(*card) for card in start.DEMO_CARDS]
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
