import sqlite3

DB_PATH = "cards.db"


def get_conn():
    """Создаёт соединение с SQLite и включает доступ по именам колонок."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # row["word"] вместо row[0]
    return conn


def init_db():
    """Создаёт таблицу cards, если её ещё нет."""
    conn = get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS cards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            word TEXT NOT NULL,                 -- английское слово
            definition TEXT NOT NULL,           -- перевод / определение
            easy_factor REAL NOT NULL DEFAULT 2.5,
            user_id INTEGER NOT NULL,
            UNIQUE(word, user_id)               -- одно слово не дублируется у пользователя
        )
    """)
    conn.commit()
    conn.close()


def add_word(word, definition, user_id, easy_factor=2.5):
    """Добавляет слово пользователю, если такого ещё нет."""
    conn = get_conn()

    # Проверяем, есть ли уже это слово у пользователя (как на скриншоте)
    res = conn.execute(
        "SELECT 1 FROM cards WHERE word = ? AND user_id = ?",
        (word, user_id),
    ).fetchone()

    if res:
        conn.close()
        return False  # слово уже существует

    # Вставляем новое слово
    conn.execute(
        "INSERT INTO cards (word, definition, easy_factor, user_id) VALUES (?, ?, ?, ?)",
        (word, definition, easy_factor, user_id),
    )
    conn.commit()
    conn.close()
    return True