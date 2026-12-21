import random
import os


def load_vocabulary(vocabulary_file="vocabulary"):
    """Загружает словарь как список пар (слово, easy_factor)."""
    if not os.path.exists(vocabulary_file):
        return []

    words = []
    with open(vocabulary_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            # пропускаем пустые строки и комментарии
            if not line or line.startswith("#"):
                continue
            if ";" in line:
                word, ef = line.split(";", 1)
                try:
                    ef = float(ef)
                except ValueError:
                    ef = 2.5  # значение по умолчанию
                words.append((word.strip(), ef))
            else:
                words.append((line, 2.5))
    return words


def get_five_words(vocabulary_file="vocabulary", count=5):

    words = load_vocabulary(vocabulary_file)

    # если слов меньше, чем нужно — играть нельзя
    if len(words) < count:
        print("Пройди больше уроков, чтобы играть")
        return None

    max_ef = max(ef for _, ef in words)
    min_ef = min(ef for _, ef in words)

    # если все EF одинаковые — вероятности равные
    if max_ef == min_ef:
        probabilities = [0.5] * len(words)
    else:
        # масштабируем EF/max_EF в открытый интервал (0, 1):
        # максимум → 0.99, минимум → 0.01
        probabilities = [0.01 + 0.98 * (ef / max_ef) for _, ef in words]

    # выбираем count слов с учётом вероятностей
    chosen = random.choices(words, weights=probabilities, k=count)

    # убираем дубликаты, сохраняя порядок
    unique_chosen = []
    seen = set()
    for word, ef in chosen:
        if word not in seen:
            seen.add(word)
            unique_chosen.append((word, ef))

    # если после удаления дубликатов слов меньше — добираем из оставшихся
    if len(unique_chosen) < count:
        remaining = [(w, ef) for w, ef in words if w not in seen]
        random.shuffle(remaining)
        unique_chosen.extend(remaining[:count - len(unique_chosen)])

    # финальная проверка: всё ещё не хватает слов
    if len(unique_chosen) < count:
        print("Пройди больше уроков, чтобы играть")
        return None

    return unique_chosen