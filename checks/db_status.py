"""Show just the table names and row counts. No external packages required."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3

TABLES = {
    "users": "Ученики и анкеты",
    "sessions": "Сеансы, включая закрытые",
    "interests": "Интересы",
    "attempts": "Попытки",
    "observations": "Результаты по словам и темам",
    "goals": "Цели и повторение",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    path = parser.parse_args().database.expanduser()
    try:
        path.stat()
    except FileNotFoundError:
        print("Файл базы пока не создан." if path.parent.is_dir() else "Каталог базы не найден.")
        return
    except PermissionError:
        parser.error("Нет доступа к каталогу базы.")
    if not path.is_file() or path.is_symlink():
        parser.error("Ожидается обычный файл SQLite.")
    try:
        uri = path.absolute().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN")
            names = {r[0] for r in db.execute(
                "SELECT name FROM sqlite_schema WHERE type='table'")}
            print(f"{'Таблица':<15} {'Строк':>8}   Содержимое")
            for name, label in TABLES.items():
                rows = db.execute(f"SELECT count(*) FROM {name}").fetchone()[0] if name in names else "нет"
                print(f"{name:<15} {rows:>8}   {label}")
    except sqlite3.Error:
        parser.error("Не удалось прочитать SQLite. Проверьте права, формат файла и доступ к WAL.")


if __name__ == "__main__":
    main()
