"""Локальный пример, например python vocloader.py 42. Не обращается к сайту."""
import argparse

from db import init_db, add_word
from start import get_five_words, is_correct_letter
from web_demo.parts.games import DEMO_CARDS


def start_game(user_id):
    """Запускает раунд: получает 5 слов и выводит их данные."""
    round_words = get_five_words(user_id)
    if round_words is None:
        print("Пройди больше уроков, чтобы играть")
        return

    for rw in round_words:
        print(f"Слово: {rw['word']} — {rw['definition']} (EF={rw['easy_factor']})")
        print(f"  Буквы слова:  {rw['letters']}")
        print(f"  Лишние буквы: {rw['extra_letters']}")
        print(f"  Банк на поле: {rw['bank']}")

        # Пример проверки правильной буквы на шаге 0
        ok = is_correct_letter(rw, 0, rw["letters"][0])
        print(f"  Проверка шага 0: {ok}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Проверка Змейки на пяти примерах в локальной cards.db.")
    parser.add_argument("user_id", type=int, help="Номер ученика в локальной базе")
    args = parser.parse_args()
    if not 0 < args.user_id < 2**63:
        parser.error("Нужен положительный номер ученика в диапазоне SQLite")
    init_db()
    for word, definition, ef in DEMO_CARDS:
        add_word(word, definition, args.user_id, easy_factor=ef)
    start_game(args.user_id)
