"""Подготовка раунда для сайта и консольного примера без доступа к базе."""
import random
import re
from string import ascii_lowercase


DEMO_CARDS = (
    ("apple", "яблоко", 2.5),
    ("house", "дом", 2.1),
    ("water", "вода", 1.8),
    ("chair", "стул", 2.4),
    ("bread", "хлеб", 1.9),
)


def make_round_word(word, definition, easy_factor, extra_count=3):
    """На поле нужны все буквы слова, включая повторы, и три случайные."""
    letters = list(word.lower())
    extra_letters = random.choices(ascii_lowercase, k=extra_count)
    bank = letters + extra_letters
    random.shuffle(bank)
    return {
        "word": word,
        "definition": definition,
        "easy_factor": easy_factor,
        "letters": letters,
        "extra_letters": extra_letters,
        "bank": bank,
        "word_index": 0,
    }


def prepare_round(cards, count=5, extra_count=3):
    """Выбираем разные слова. Чем больше easy_factor, тем выше шанс выбора."""
    remaining = list(cards)
    if len(remaining) < count:
        return None
    max_ef = max(ef for _, _, ef in remaining)
    weights = [0.01 + 0.98 * ef / max_ef for _, _, ef in remaining] if max_ef > 0 else None
    result = []
    for _ in range(count):
        index = random.choices(range(len(remaining)), weights=weights)[0]
        if weights:
            weights.pop(index)
        word, definition, ef = remaining.pop(index)
        result.append(make_round_word(word, definition, ef, extra_count))
    return result


def snake_round(cards):
    """Словарь сайта отдаёт карточки без коэффициента. У них равные шансы."""
    words = {}
    for card in cards:
        word = (card.get("word") or "").strip()
        definition = (card.get("translation") or "").strip() or (card.get("meaning") or "").strip()
        if definition and re.fullmatch(r"[a-zA-Z]{1,10}", word):
            words.setdefault(word.lower(), definition)

    # В учебном словаре main есть лишь общие примеры. Используем слова из vocloader.
    selected = prepare_round([(word, meaning, 2.5) for word, meaning in words.items()])
    source = "personal" if selected else "demo"
    if not selected:
        selected = [make_round_word(*card) for card in DEMO_CARDS]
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
