import random
if __package__:
    from .db import get_conn
else:
    from db import get_conn

# Алфавит для генерации лишних букв
ALPHABET = "abcdefghijklmnopqrstuvwxyz"


def get_user_cards(user_id):
    """Возвращает все слова пользователя: (word, definition, easy_factor)."""
    conn = get_conn()
    rows = conn.execute(
        "SELECT word, definition, easy_factor FROM cards WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    conn.close()
    return [(r["word"], r["definition"], float(r["easy_factor"])) for r in rows]


def make_round_word(word, definition, easy_factor, extra_count=3):
    """
    Готовит одно слово для раунда змейки.
    Возвращает словарь с буквами слова, лишними буквами и банком на поле.
    """
    letters = list(word.lower())  # правильные буквы в порядке слова

    # Лишние буквы, которых нет в слове (или могут быть, но не обязательны)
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


def get_five_words(user_id, count=5, extra_count=3):
    """
    Выбирает count уникальных слов пользователя с учётом easy_factor.
    Вероятность = EF / max_EF, масштабированная в (0, 1).
    Возвращает список подготовленных слов для раунда или None.
    """
    cards = get_user_cards(user_id)

    # Недостаточно слов для раунда
    if len(cards) < count:
        print("Пройди больше уроков, чтобы играть")
        return None

    max_ef = max(ef for _, _, ef in cards)
    min_ef = min(ef for _, _, ef in cards)

    # Если все EF одинаковые — равные вероятности
    if max_ef == min_ef:
        weights = [0.5] * len(cards)
    else:
        # Масштабируем в открытый интервал (0, 1):
        # максимум → 0.99, минимум → 0.01
        weights = [0.01 + 0.98 * (ef / max_ef) for _, _, ef in cards]

    # Случайный выбор count слов с учётом весов
    chosen = random.choices(cards, weights=weights, k=count)

    # Убираем дубликаты, сохраняя порядок
    unique = []
    seen = set()
    for w, d, ef in chosen:
        if w not in seen:
            seen.add(w)
            unique.append((w, d, ef))

    # Если дубликатов было много — добираем из оставшихся
    if len(unique) < count:
        rest = [(w, d, ef) for w, d, ef in cards if w not in seen]
        random.shuffle(rest)
        unique.extend(rest[:count - len(unique)])

    # Финальная проверка
    if len(unique) < count:
        print("Пройди больше уроков, чтобы играть")
        return None

    # Превращаем каждое слово в структуру для змейки
    return [make_round_word(w, d, ef, extra_count=extra_count) for w, d, ef in unique]