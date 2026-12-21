from vocabulary_loader import get_five_words


def start_game():
    """Вызывает выбор 5 слов и выводит их."""
    result = get_five_words("vocabulary", count=5)
    if result is None:
        # сообщение уже выведено внутри get_five_words
        return

    for word, ef in result:
        print(f"{word} (EF = {ef})")


if __name__ == "__main__":
    start_game()