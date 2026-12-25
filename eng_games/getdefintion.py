import os  # импорт модуля для проверки существования файла


def get_masked_definition(word, vocabulary_file="vocabulary", mask="_________"):
    """
    Ищет слово в файле vocabulary (формат: слово - определение)
    и возвращает строку: _________ - определение.
    Если слово не найдено — возвращает None.
    """
    # проверяем, существует ли файл
    if not os.path.exists(vocabulary_file):
        return None  # файла нет — вернуть пустой результат

    # открываем файл только для чтения в кодировке UTF-8
    with open(vocabulary_file, "r", encoding="utf-8") as f:
        # перебираем файл построчно
        for line in f:
            line = line.strip()  # убираем пробелы и переносы по краям

            # пропускаем пустые строки и комментарии
            if not line or line.startswith("#"):
                continue

            # если в строке есть разделитель " - "
            if " - " in line:
                # делим строку на слово и определение (только по первому тире)
                en, definition = line.split(" - ", 1)

                # сравниваем слово из файла с искомым без учёта регистра
                if en.strip().lower() == word.strip().lower():
                    # возвращаем маску и определение
                    return f"{mask} - {definition.strip()}"

    return None  # слово не найдено