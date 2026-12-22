"""Работа с локальной cards.db. Сайт читает словарь через API по сеансу."""
from db import get_conn
from web_demo.parts.games import make_round_word, prepare_round


def get_user_cards(user_id):
    """Возвращает все слова пользователя: (word, definition, easy_factor)."""
    conn = get_conn()
    rows = conn.execute(
        "SELECT word, definition, easy_factor FROM cards WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    conn.close()
    return [(r["word"], r["definition"], float(r["easy_factor"])) for r in rows]


def is_correct_letter(round_word, step, eaten_letter):
    """
    Проверяет, правильная ли буква съедена на шаге `step`.
    step — индекс текущей буквы в слове (0, 1, 2...).
    """
    letters = round_word["letters"]
    if step < 0 or step >= len(letters):
        return False
    return eaten_letter.lower() == letters[step].lower()


def get_five_words(user_id, count=5, extra_count=3):
    """Подготовить раунд по карточкам указанного ученика из локальной базы."""
    return prepare_round(get_user_cards(user_id), count, extra_count)
