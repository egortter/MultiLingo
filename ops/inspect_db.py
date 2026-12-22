"""Учебная база в памяти или просмотр готового файла SQLite только для чтения."""
from contextlib import closing, ExitStack
from pathlib import Path
import sqlite3
import sys
import time

TABLES = {
    "users": "Ученики", "sessions": "Сеансы",
    "interests": "Интересы", "attempts": "Попытки", "observations": "Результаты", "goals": "Цели",
    "cards": "Слова", "relatives": "Кандидаты",
    "daily_stats": "Занятия по дням", "user_streaks": "Серии занятий",
}
WORDS_SQL = "SELECT user_id, word, translation, meaning, next_due_at FROM cards ORDER BY id DESC LIMIT 20"
HIDDEN = {("users", "email"), ("users", "login"), ("sessions", "token_hash")}


def configure(db, live):
    def authorize(action, arg1, arg2, database, source):
        if action in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH, sqlite3.SQLITE_PRAGMA):
            return sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_FUNCTION and arg2 == "load_extension":
            return sqlite3.SQLITE_DENY
        if live and action == sqlite3.SQLITE_READ and (arg1, arg2) in HIDDEN:
            return sqlite3.SQLITE_IGNORE
        return sqlite3.SQLITE_OK

    db.execute("PRAGMA trusted_schema = OFF")
    db.execute("PRAGMA temp_store = MEMORY")
    db.execute("PRAGMA foreign_keys = ON")
    if live:
        db.execute("PRAGMA query_only = ON")
    db.set_authorizer(authorize)


def schema(db):
    return dict(db.execute("""
        SELECT name, sql FROM sqlite_schema
        WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name
    """))


def cell(value):
    text = "NULL" if value is None else str(value)
    return "".join(ch if ch.isprintable() else " " for ch in text[:256])


def show(db, sql):
    deadline = time.monotonic() + 3
    db.set_progress_handler(lambda: time.monotonic() > deadline, 5000)
    try:
        with closing(db.execute(sql)) as cur:
            if cur.description is None:
                print("Готово.")
                return
            rows = cur.fetchmany(21)
            print(" | ".join(cell(col[0]) for col in cur.description))
            for row in rows[:20]:
                print(" | ".join(map(cell, row)))
            if not rows:
                print("Пока нет строк.")
            if len(rows) > 20:
                print("Показаны первые 20 строк. Для остальных используй LIMIT и OFFSET.")
    finally:
        db.set_progress_handler(None, 0)


def menu(db, sample=False):
    names = schema(db)
    for i, (name, description) in enumerate(TABLES.items(), 1):
        if name in names:
            count = db.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]
            print(f"  {i}   {name:15} {description:14} {count:>6}")
    first = next((name for name in TABLES if name in names), None)
    if first:
        print(f"\nНомер или имя таблицы — посмотреть строки.  .schema {first} — структура")
        print(f"Один запрос в строку, например SELECT * FROM {first} LIMIT 5")
    print(".tables — список таблиц    .quit — выход")
    if "cards" in names:
        print(".words — последние 20 слов")
        print(".words = " + WORDS_SQL)
    if not sample:
        print(".demo — пустая копия для записи    .live — исходный файл")
    print()


def main(path):
    with ExitStack() as stack:
        demo = stack.enter_context(closing(sqlite3.connect(":memory:", isolation_level=None)))
        configure(demo, False)
        live = None
        if path is None:
            demo.executescript(SAMPLE_SQL)
            print("MultiLingo · учебная база в памяти · 3 вымышленных ученика")
            print("При выходе изменения исчезнут. Подключения к серверу нет.")
        else:
            live = stack.enter_context(closing(sqlite3.connect(
                path.resolve(strict=True).as_uri() + "?mode=ro", uri=True, timeout=2, isolation_level=None)))
            configure(live, True)
            for sql in schema(live).values():
                demo.execute(sql)
            print("MultiLingo · файл только для чтения · видны хеши логинов и паролей, не показывайте экран посторонним")
            print(path)
        db = demo if live is None else live
        print("      Таблица         Содержимое      Строк")
        menu(db, live is None)
        while True:
            try:
                line = input("Чтение > " if db is live else "Пробная > ").strip()
                if not line:
                    continue
                if line in (".quit", ".exit", "выход"):
                    break
                if line == ".words":
                    if "cards" in schema(db):
                        show(db, WORDS_SQL)
                    else:
                        print("В этой базе пока нет таблицы cards.")
                    continue
                if line in (".demo", ".live"):
                    if live is None:
                        print("Открыта только учебная база. Чтобы начать заново, перезапусти программу.")
                        continue
                    db = demo if line == ".demo" else live
                    print("Исходный файл, только чтение." if db is live else
                          "Копия структуры в памяти. Можно писать. При выходе изменения исчезнут.")
                elif line in (".tables", ".help", "?"):
                    menu(db, live is None)
                elif line.startswith(".schema"):
                    definitions = schema(db)
                    name = line[len(".schema"):].strip()
                    print(definitions.get(name, "Нет такой таблицы.") if name else
                          "\n".join(definitions.values()))
                else:
                    if line in [str(i) for i in range(1, len(TABLES) + 1)]:
                        line = list(TABLES)[int(line) - 1]
                    if line in TABLES:
                        line = f'SELECT * FROM "{line}" LIMIT 21'
                    show(db, line)
            except sqlite3.Error as error:
                print("Ошибка SQL —", cell(error))
                if db is live:
                    print("Для изменений введи .demo")
            except (EOFError, KeyboardInterrupt):
                break


# Шесть таблиц из app/db.py и две из web_demo/parts/word_store.py.
# Только вымышленные строки. Команда --sample работает одним файлом без сети.
SAMPLE_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    login_hash TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    display_name TEXT NOT NULL DEFAULT '',
    native_language TEXT NOT NULL DEFAULT '',
    english_level TEXT NOT NULL DEFAULT 'A1',
    learning_goal TEXT NOT NULL DEFAULT '',
    study_frequency TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    expires_at TEXT NOT NULL,
    revoked_at TEXT
);

CREATE TABLE IF NOT EXISTS interests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 1 CHECK(priority BETWEEN 1 AND 5),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE(user_id, name COLLATE NOCASE)
);

CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    activity_type TEXT NOT NULL,
    score REAL,
    max_score REAL,
    duration_seconds INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE(id, user_id)
);

CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    attempt_id INTEGER NOT NULL,
    item_type TEXT NOT NULL,
    item_key TEXT NOT NULL,
    display TEXT NOT NULL,
    is_correct INTEGER NOT NULL CHECK(is_correct IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY(attempt_id, user_id) REFERENCES attempts(id, user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS goals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    item_type TEXT NOT NULL,
    item_key TEXT NOT NULL,
    display TEXT NOT NULL,
    mastery_score REAL NOT NULL DEFAULT 0,
    attempts_count INTEGER NOT NULL DEFAULT 0,
    correct_count INTEGER NOT NULL DEFAULT 0,
    wrong_count INTEGER NOT NULL DEFAULT 0,
    priority INTEGER NOT NULL DEFAULT 2,
    status TEXT NOT NULL DEFAULT 'learning'
        CHECK(status IN ('learning', 'needs_review', 'mastered')),
    next_review_at TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE(user_id, item_type, item_key)
);

CREATE TABLE IF NOT EXISTS cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    word TEXT NOT NULL, meaning TEXT, translation TEXT,
    frequency_rank INTEGER NOT NULL,
    easy_factor REAL DEFAULT 2.5, repetitions INTEGER DEFAULT 0,
    interval INTEGER DEFAULT 0, reviewed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    next_due_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, word)
);

CREATE TABLE IF NOT EXISTS relatives (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    word TEXT NOT NULL, frequency_rank INTEGER NOT NULL,
    UNIQUE(user_id, word)
);

CREATE INDEX IF NOT EXISTS idx_sessions_user
    ON sessions(user_id);

CREATE INDEX IF NOT EXISTS idx_attempts_user_created
    ON attempts(user_id, created_at);

CREATE INDEX IF NOT EXISTS idx_observations_user_attempt
    ON observations(user_id, attempt_id);

CREATE INDEX IF NOT EXISTS idx_interests_user_priority
    ON interests(user_id, priority DESC);

CREATE INDEX IF NOT EXISTS idx_goals_user_status
    ON goals(user_id, status);

CREATE INDEX IF NOT EXISTS idx_goals_user_review
    ON goals(user_id, next_review_at);

INSERT INTO users (id, login_hash, password_hash, display_name, learning_goal) VALUES
  (1, 'key-one', 'sample-hash-one', 'Alex', 'travel'),
  (2, 'key-two', 'sample-hash-two', 'Sam', 'study'),
  (3, 'key-three', 'sample-hash-three', 'Kim', 'friends');

INSERT INTO interests (user_id, name) VALUES
  (1, 'sport'), (1, 'film'), (2, 'science'), (3, 'music');

INSERT INTO attempts (id, user_id, activity_type, score, max_score) VALUES
  (1, 1, 'lesson:1', 0, 1), (2, 1, 'lesson:1', 1, 1), (3, 2, 'lesson:1', 1, 1);

INSERT INTO observations (user_id, attempt_id, item_type, item_key, display, is_correct)
  SELECT user_id, id, 'topic', activity_type, 'Задание 1', score FROM attempts;

INSERT INTO goals (user_id, item_type, item_key, display, attempts_count, correct_count, wrong_count)
  SELECT user_id, 'topic', activity_type, 'Задание 1', COUNT(*), SUM(score), COUNT(*) - SUM(score)
  FROM attempts GROUP BY user_id, activity_type;

INSERT INTO cards (user_id, word, translation, meaning, frequency_rank) VALUES
  (1, 'journey', 'путешествие', 'a trip', 65),
  (2, 'calm', 'спокойный', 'peaceful', 70),
  (3, 'journey', 'путешествие', 'a trip', 65);

INSERT INTO relatives (user_id, word, frequency_rank) VALUES
  (1, 'travel', 80), (2, 'quiet', 72), (3, 'trip', 69);
"""


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("python ops/inspect_db.py --sample  |  python ops/inspect_db.py path/to/site.sqlite3")
    try:
        main(None if sys.argv[1] == "--sample" else Path(sys.argv[1]))
    except (OSError, sqlite3.Error) as error:
        raise SystemExit(f"Не удалось открыть базу — {error}") from None
