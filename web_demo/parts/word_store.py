"""Общая SQLite сайта. Служба словаря получает только слова текущего ученика."""
from contextlib import closing
from pathlib import Path
import sqlite3

# Порядок полей соответствует vocabulary/db_Vocabulary.py и main.show_table.
CARD = "word, meaning, translation, frequency_rank, easy_factor, repetitions, interval, reviewed_at, next_due_at"
RELATIVE = "word, frequency_rank, meaning, translation"


def initialize(db):
    # Отдельные execute оставляют управление транзакцией скрипту переноса.
    db.execute("""
        CREATE TABLE IF NOT EXISTS cards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            word TEXT NOT NULL, meaning TEXT, translation TEXT,
            frequency_rank INTEGER NOT NULL,
            easy_factor REAL DEFAULT 2.5, repetitions INTEGER DEFAULT 0,
            interval INTEGER DEFAULT 0, reviewed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            next_due_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, word)
        )""")
    db.execute("""
        CREATE TABLE IF NOT EXISTS relatives (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            word TEXT NOT NULL, meaning TEXT, translation TEXT,
            frequency_rank INTEGER NOT NULL,
            UNIQUE(user_id, word)
        )""")
    # Старые рекомендации содержат только частотность. Порядок столбцов в
    # файле и в чистой базе может различаться, поэтому везде указываем имена.
    columns = {row[1] for row in db.execute("PRAGMA table_info(relatives)")}
    for name in ("meaning", "translation"):
        if name not in columns:
            db.execute(f"ALTER TABLE relatives ADD COLUMN {name} TEXT")


def word_key(word):
    return word.casefold().replace("’", "'")


def hidden_words(db, uid):
    # У старых баз уроков до подключения словаря таблицы могло ещё не быть.
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cards'").fetchone():
        return set()
    # В старой базе могут одновременно лежать, например, Home и home.
    # Возврат одной карточки снимает исключение для обоих написаний.
    return {word_key(row[0]) for row in db.execute("""
        SELECT word FROM cards WHERE user_id=?
        GROUP BY replace(word, '’', char(39)) COLLATE NOCASE HAVING min(easy_factor)>=1e9
    """, (uid,))}


def delete_cards_api(db, user_id, word):
    """Адаптация удаления Аяза для открытого соединения сайта или гостя."""
    word = word_key(word)
    # Первым запросом захватываем запись. Не вставляем произвольное слово
    # от клиента и не удаляем историю ответов. Карточка служит отметкой отказа.
    with db:
        changed = db.execute("""
            UPDATE cards SET easy_factor=1e9, next_due_at='9999-12-31T23:59:59'
            WHERE user_id=? AND replace(word, '’', char(39))=? COLLATE NOCASE
        """, (user_id, word)).rowcount
        if not changed:
            changed = db.execute("""
                INSERT INTO cards (user_id, word, meaning, translation, frequency_rank, easy_factor, next_due_at)
                SELECT user_id, word, meaning, translation, frequency_rank, 1e9, '9999-12-31T23:59:59'
                FROM relatives WHERE user_id=? AND replace(word, '’', char(39))=? COLLATE NOCASE LIMIT 1
            """, (user_id, word)).rowcount
        db.execute("""
            DELETE FROM relatives WHERE user_id=? AND replace(word, '’', char(39))=? COLLATE NOCASE
        """, (user_id, word))
    return {"removed": bool(changed)}


def restore(db, uid, card, rank):
    """Только явное добавление вручную начинает повторение заново."""
    return db.execute("""
        UPDATE cards SET meaning=?, translation=?, frequency_rank=?, easy_factor=2.5,
            repetitions=0, interval=0, reviewed_at=CURRENT_TIMESTAMP, next_due_at=CURRENT_TIMESTAMP
        WHERE user_id=? AND word=? AND easy_factor>=1e9
    """, (card["meaning"], card["translation"], rank, uid, card["word"])).rowcount == 1


def dispatch(path, request, invoke):
    uid, action = request["user"], request["action"]
    with closing(sqlite3.connect(Path(path).resolve(strict=True).as_uri() + "?mode=rw",
                                 uri=True, timeout=10)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        if action == "remove":
            return delete_cards_api(db, uid, request["text"])
        if action == "hidden":
            return {"words": sorted(hidden_words(db, uid))}
        with db:
            db.execute("BEGIN")
            cards = db.execute(f"SELECT {CARD} FROM cards WHERE user_id=? ORDER BY id", (uid,)).fetchall()
            relatives = db.execute(f"SELECT {RELATIVE} FROM relatives WHERE user_id=? ORDER BY id",
                                   (uid,)).fetchall()

        # Ответ модели может занимать десятки секунд. В это время другие ученики
        # могут сохранять профиль, результаты упражнений и оценки карточек.
        result = invoke({**request, "run": "shared", "cards": cards, "relatives": relatives})
        change = result.pop("_change", {})
        if not change:
            return result
        with db:
            if action == "answer" and result.get("saved"):
                word = request["text"]
                old = next(row for row in cards if row[0] == word)
                # При одновременных ответах из двух вкладок пропускаем только первый.
                cursor = db.execute("""
                    UPDATE cards SET easy_factor=?, repetitions=?, interval=?, reviewed_at=?, next_due_at=?
                    WHERE user_id=? AND word=? AND next_due_at=? AND easy_factor<1e9
                """, (*change["review"], uid, word, old[-1]))
                return {"saved": cursor.rowcount == 1}

            if action in ("add", "relative") and result.get("added"):
                card = result["card"]
                word = card["word"]
                db.execute("BEGIN IMMEDIATE")
                if action == "add" and change.get("restore"):
                    result["added"] = restore(db, uid, card, change["rank"])
                    return result
                # Слово могли скрыть из другой вкладки, пока шёл запрос к модели.
                if word_key(word) in hidden_words(db, uid):
                    return {"error": "missing"}
                cursor = db.execute("""
                    INSERT INTO cards (user_id, word, meaning, translation, frequency_rank)
                    VALUES (?, ?, ?, ?, ?) ON CONFLICT(user_id,word) DO NOTHING
                """, (uid, word, card["meaning"], card["translation"], change["rank"]))
                if not cursor.rowcount:
                    result["added"] = False
                db.execute("DELETE FROM relatives WHERE user_id=? AND word=? COLLATE NOCASE", (uid, word))

            if "definition" in change:
                meaning, translation, frequency = change["definition"]
                db.execute("""
                    UPDATE relatives SET meaning=?, translation=?, frequency_rank=?
                    WHERE user_id=? AND word=? COLLATE NOCASE
                """, (meaning, translation, frequency, uid, request["text"]))

            # Стартовый набор и вновь найденные слова. Не возвращаем в кандидаты
            # слово, которое уже успели сохранить из другой вкладки.
            db.executemany("""
                INSERT INTO relatives (user_id, word, frequency_rank, meaning, translation)
                SELECT ?, ?, ?, ?, ? WHERE NOT EXISTS (
                    SELECT 1 FROM cards WHERE user_id=? AND word=? COLLATE NOCASE
                ) ON CONFLICT(user_id,word) DO NOTHING
            """, [(uid, word, rank, meaning, translation, uid, word)
                  for word, rank, meaning, translation in change.get("relatives", [])])
        return result
