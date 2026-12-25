from contextlib import closing
import json
import logging
from urllib.parse import urlencode
from urllib.request import urlopen

if __package__:
    from .db_Vocabulary import get_conn
else:  # Прямой запуск vocabulary/main.py.
    from db_Vocabulary import get_conn


def _word_details(word):
    # При работе с уже заполненными карточками модель и wordfreq не нужны.
    if __package__:
        from .ai import get_everything, get_frequency
    else:
        from ai import get_everything, get_frequency
    info = get_everything(word)
    return get_frequency(word), info["meaning"], info["translation"]


def get_related(word):
    result = []
    for param, count in (("rel_ant", 1), ("rel_trg", 3)):
        query = urlencode({param: word, "max": count})
        with urlopen(f"https://api.datamuse.com/words?{query}", timeout=5) as response:
            items = json.load(response)
        for item in items if isinstance(items, list) else []:
            if isinstance(item, dict) and isinstance(item.get("word"), str):
                result.append(item["word"])
    return result


def add_word(word, user_id, meaning="-", translation="-", freq="-"):
    with closing(get_conn()) as conn:
        exists = "SELECT 1 FROM cards WHERE word = ? AND user_id = ?"
        if conn.execute(exists, (word, user_id)).fetchone():
            return

        if freq == "-":
            freq, meaning, translation = _word_details(word)

        # Сеть не должна удерживать блокировку записи в словарь других учеников.
        try:
            candidates = get_related(word)
        except (OSError, ValueError):
            logging.getLogger(__name__).warning("Связанные слова временно недоступны")
            candidates = []

        related = []
        for candidate in dict.fromkeys(candidates):
            if candidate == word or conn.execute(
                "SELECT 1 FROM relatives WHERE word = ? AND user_id = ?", (candidate, user_id)
            ).fetchone():
                continue
            related.append((user_id, candidate, *_word_details(candidate)))

        with conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute(exists, (word, user_id)).fetchone():
                return
            conn.execute(
                "INSERT INTO cards (word, frequency_rank, meaning, translation, user_id) VALUES (?, ?, ?, ?, ?)",
                (word, freq, meaning, translation, user_id),
            )
            conn.execute("DELETE FROM relatives WHERE word = ? AND user_id = ?", (word, user_id))
            conn.executemany(
                """INSERT INTO relatives (user_id, word, frequency_rank, meaning, translation)
                   SELECT ?1, ?2, ?3, ?4, ?5
                   WHERE NOT EXISTS (SELECT 1 FROM relatives WHERE user_id = ?1 AND word = ?2)
                     AND NOT EXISTS (SELECT 1 FROM cards WHERE user_id = ?1 AND word = ?2)""",
                related,
            )
