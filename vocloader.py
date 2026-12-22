from db import init_db, add_word
from vocabulary_loader import get_five_words, is_correct_letter

USER_ID = 1


def start_game():
    """Запускает раунд: получает 5 слов и выводит их данные."""
    round_words = get_five_words(USER_ID, count=5)

    # Если слов недостаточно — сообщение уже выведено внутри
    if round_words is None:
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
    init_db()

    # Пример добавления слов (если ещё нет)
    add_word("apple", "яблоко", USER_ID, easy_factor=2.5)
    add_word("house", "дом", USER_ID, easy_factor=2.1)
    add_word("water", "вода", USER_ID, easy_factor=1.8)
    add_word("chair", "стул", USER_ID, easy_factor=2.4)
    add_word("bread", "хлеб", USER_ID, easy_factor=1.9)

    start_game()