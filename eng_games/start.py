import random
from contextlib import closing

# Алфавит для генерации лишних букв
ALPHABET = "abcdefghijklmnopqrstuvwxyz"


DEMO_CARDS = (
    ("apple", "яблоко", 2.5),
    ("house", "дом", 2.1),
    ("water", "вода", 1.8),
    ("chair", "стул", 2.4),
    ("bread", "хлеб", 1.9),
)


def get_user_cards(user_id):
    """Только для запуска из терминала. Сайт передаёт готовые карточки."""
    from .db import get_conn

    with closing(get_conn()) as conn:
        rows = conn.execute(
            "SELECT word, definition, easy_factor FROM cards WHERE user_id = ?",
            (user_id,),
        ).fetchall()
    return [(r["word"], r["definition"], float(r["easy_factor"])) for r in rows]


def make_round_word(word, definition, easy_factor, extra_count=3):
    """
    Готовит одно слово для раунда змейки.
    Возвращает словарь с буквами слова, лишними буквами и банком на поле.
    """
    letters = list(word.lower())  # правильные буквы в порядке слова

    # Дополнительная буква может совпасть с одной из букв слова.
    extra_letters = [random.choice(ALPHABET) for _ in range(extra_count)]

    # Банк букв на поле = буквы слова + лишние, перемешанные
    bank = letters + extra_letters
    random.shuffle(bank)

    return {
        "word": word,                 # слово целиком
        "definition": definition,     # перевод
        "easy_factor": easy_factor,   # сложность
        "letters": letters,           # ['a','p','p','l','e']
        "extra_letters": extra_letters,  # лишние буквы
        "bank": bank,                 # всё, что лежит на поле
        "word_index": 0,              # текущий индекс буквы в слове (0..len-1)
    }


def is_correct_letter(round_word, step, eaten_letter):
    """
    Проверяет, правильная ли буква съедена на шаге `step`.
    step — индекс текущей буквы в слове (0, 1, 2...).
    """
    letters = round_word["letters"]
    if step < 0 or step >= len(letters):
        return False
    return eaten_letter.lower() == letters[step].lower()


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


def get_five_words(user_id, count=5, extra_count=3):
    """Локальный пример. Ученика явно задают при запуске python -m eng_games."""
    return prepare_round(get_user_cards(user_id), count, extra_count)
