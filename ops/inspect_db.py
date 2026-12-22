"""Консоль для владельца MultiLingo. Рабочая БД открывается только для чтения."""
from contextlib import closing, ExitStack
from pathlib import Path
import sqlite3
import sys
import time

TABLES = {
    "users": "Ученики", "web_profiles": "Анкеты", "sessions": "Сеансы",
    "interests": "Интересы", "attempts": "Попытки", "observations": "Результаты", "goals": "Цели",
}
HIDDEN = {("users", "email"), ("users", "password_hash"), ("sessions", "token_hash")}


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
    return "".join(ch if ch.isprintable() else " " for ch in text[:80])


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


def menu(db):
    names = schema(db)
    for i, (name, description) in enumerate(TABLES.items(), 1):
        if name in names:
            count = db.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]
            print(f"  {i}   {name:15} {description:14} {count:>6}")
    print("""
Номер или имя таблицы — посмотреть строки.  .schema users — структура
.tables — обновить список    .demo — пробная база    .live — рабочая    .quit — выход
Можно ввести один запрос в строку, например SELECT id, learning_goal FROM users
""")


def main(path):
    with ExitStack() as stack:
        live = stack.enter_context(closing(sqlite3.connect(
            path.resolve(strict=True).as_uri() + "?mode=ro", uri=True, timeout=2, isolation_level=None)))
        configure(live, True)
        demo = stack.enter_context(closing(sqlite3.connect(":memory:", isolation_level=None)))
        configure(demo, False)
        for sql in schema(live).values():
            demo.execute(sql)
        db = live
        print("MultiLingo · рабочая база · только чтение · данные входа скрыты")
        print(path)
        print("      Таблица         Содержимое      Строк")
        menu(db)
        while True:
            try:
                line = input("Чтение > " if db is live else "Пробная > ").strip()
                if not line:
                    continue
                if line in (".quit", ".exit", "выход"):
                    break
                if line in (".demo", ".live"):
                    db = demo if line == ".demo" else live
                    print("Рабочая база, только чтение." if db is live else
                          "Копия структуры в памяти. Можно писать. При выходе изменения исчезнут.")
                elif line in (".tables", ".help", "?"):
                    menu(db)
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


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("python3 -B ops/inspect_db.py /path/to/site.sqlite3")
    main(Path(sys.argv[1]))
