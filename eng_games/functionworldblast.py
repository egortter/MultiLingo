import os
import random

LEVELS = {
    1: {"cefr": "A1–A2", "win": 10, "lose": 5,  "max_len": 6},
    2: {"cefr": "B1–B2", "win": 24, "lose": 8,  "max_len": 10},
    3: {"cefr": "C1–C2", "win": 40, "lose": 13, "max_len": 20},
}


def load_vocabulary(vocabulary_file="vocabulary"):
    """
    Загружает словарь из файла.
    Формат строки: слово;easy_factor;перевод
    """
    if not os.path.exists(vocabulary_file):
        return []

    words = []
    with open(vocabulary_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue

            parts = line.split(";")
            if len(parts) < 2:
                continue

            en = parts[0].strip().lower()
            try:
                ef = float(parts[1])
            except ValueError:
                ef = 2.5
            ru = parts[2].strip() if len(parts) > 2 else ""

            if en:
                words.append((en, ef, ru))
    return words


def pick_levels(words):
    """Раскидывает слова по уровням по длине слова."""
    buckets = {1: [], 2: [], 3: []}
    for w in words:
        length = len(w[0])
        if length <= LEVELS[1]["max_len"]:
            buckets[1].append(w)
        elif length <= LEVELS[2]["max_len"]:
            buckets[2].append(w)
        else:
            buckets[3].append(w)
    return buckets


def get_words_for_wordblast(vocabulary_file="vocabulary", level_id=1, count=5):
    """
    Возвращает 5 уникальных слов для Word Blast:
    [{"en": "apple", "ru": "яблоко", "ef": 2.5, "idx": 2, "letter": "p"}, ...]
    idx — индекс пропущенной буквы (как в HTML: одна буква скрыта).
    """
    words = load_vocabulary(vocabulary_file)
    if not words:
        print("Не изучено новых слов. Пройдите урок, пожалуйста!")
        return None

    buckets = pick_levels(words)
    pool = buckets.get(level_id, buckets[1])

    if len(pool) < count:
        # если в уровне мало слов — берём из всех
        pool = words

    if len(pool) < count:
        print("Пройди больше уроков, чтобы играть")
        return None

    max_ef = max(ef for _, ef, _ in pool)
    min_ef = min(ef for _, ef, _ in pool)

    if max_ef == min_ef:
        weights = [0.5] * len(pool)
    else:
        # вероятность от 0 до 1, но не 0 и не 1
        weights = [0.01 + 0.98 * (ef / max_ef) for _, ef, _ in pool]

    chosen = random.choices(pool, weights=weights, k=count)

    # убираем дубликаты
    unique = []
    seen = set()
    for item in chosen:
        if item[0] not in seen:
            seen.add(item[0])
            unique.append(item)

    # добираем, если не хватило
    if len(unique) < count:
        rest = [w for w in pool if w[0] not in seen]
        random.shuffle(rest)
        unique.extend(rest[:count - len(unique)])

    if len(unique) < count:
        print("Пройди больше уроков, чтобы играть")
        return None

    result = []
    for en, ef, ru in unique:
        idx = random.randrange(len(en))  # индекс скрытой буквы
        result.append({
            "en": en,
            "ru": ru,
            "ef": ef,
            "idx": idx,
            "letter": en[idx],
        })
    return result