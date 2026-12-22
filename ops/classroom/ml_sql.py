"""MultiLingo · просмотр общей базы. Запуск: py ml_sql.py или python3 ml_sql.py."""
from contextlib import closing
import getpass
import http.client
import json
import re
import sqlite3
import ssl
import sys
import time
import warnings

HOST = "english.elcyan.online"
PATH = "/api/classroom/v1/tables"
MAX_BYTES = 3 * 1024 * 1024
COLUMNS = {
    "users": "id learning_goal login_hash password_hash",
    "interests": "id user_id category",
    "attempts": "id user_id activity_type score max_score",
    "observations": "id user_id attempt_id item_key is_correct",
    "goals": "id user_id item_key attempts_count correct_count wrong_count status",
    "sessions": "user_id session_count",
    "cards": ("id user_id word meaning translation frequency_rank easy_factor repetitions "
              "interval reviewed_at next_due_at"),
    "relatives": "id user_id word frequency_rank",
}
TEXT = {"login_hash", "password_hash", "learning_goal", "category", "activity_type", "item_key", "status",
        "word", "meaning", "translation", "reviewed_at", "next_due_at"}
REAL = {"score", "max_score", "easy_factor"}
FUNCTIONS = set("""
    abs avg coalesce count dense_rank first_value group_concat ifnull instr lag last_value
    lead length like glob lower ltrim max min nullif rank replace round row_number rtrim
    substr substring sum total trim typeof upper iif
""".split())


class ServiceError(Exception):
    """Сообщение для ученика, без заголовков и ответа сервера."""


def fetch(code):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{32}", code):
        raise ServiceError("Проверь код доступа. В нём должно быть 32 символа.")
    headers = {"Authorization": "Bearer " + code, "User-Agent": "MultiLingo-SQL/3", "X-MultiLingo-SQL": "3",
               "Cache-Control": "no-store"}
    try:
        # HTTPSConnection не переходит по перенаправлениям. Запрос не содержит SQL.
        with closing(http.client.HTTPSConnection(HOST, timeout=12, context=ssl.create_default_context())) as conn:
            conn.request("POST", PATH, headers=headers)
            with conn.getresponse() as response:
                if response.status in (401, 403):
                    raise ServiceError("Код недействителен или истёк. Попроси новый код у преподавателя.")
                if response.status == 429:
                    raise ServiceError("Слишком много запросов. Подожди минуту и попробуй снова.")
                if response.status != 200:
                    raise ServiceError(f"Данные недоступны (HTTP {response.status}). Повтори позже.")
                data = response.read(MAX_BYTES + 1)
    except (OSError, http.client.HTTPException):
        raise ServiceError("Нет связи с сервером. Проверь интернет и повтори запрос.") from None
    if len(data) > MAX_BYTES:
        raise ServiceError("Превышен размер ответа. Данные не показаны.")
    try:
        tables = json.loads(data)["tables"]
        if not isinstance(tables, dict):
            raise ValueError
        # The v1 endpoint may include an empty compatibility section for older clients.
        if "web_profiles" in tables:
            if tables.pop("web_profiles") != {"columns": ["user_id", "occupation"], "rows": []}:
                raise ValueError
        if set(tables) != set(COLUMNS):
            raise ValueError
        for name, fields in COLUMNS.items():
            cols = fields.split()
            rows = tables[name]["rows"]
            if cols != tables[name]["columns"] or not isinstance(rows, list):
                raise ValueError
            for row in rows:
                if not isinstance(row, list) or len(row) != len(cols):
                    raise ValueError
                if any(type(x) not in (int, float, str, type(None)) for x in row):
                    raise ValueError
        return tables
    except (ValueError, KeyError, TypeError, RecursionError):
        raise ServiceError("Не удалось прочитать данные. Проверь версию клиента.") from None


def authorize(action, arg1, arg2, database, source):
    if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_RECURSIVE):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ and arg1 in COLUMNS:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and arg2 in FUNCTIONS:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def cell(value):
    text = "NULL" if value is None else str(value)
    return "".join(ch if ch.isprintable() else " " for ch in text[:256])


def run(code, line):
    tables = fetch(code)
    if line == ".tables":
        print("Таблица           Строк")
        for name in COLUMNS:
            rows = tables[name]["rows"]
            if name == "sessions":
                print(f"{name:16} {len(rows):6}  по ученикам, всего сеансов {sum(r[1] for r in rows)}")
            else:
                print(f"{name:16} {len(rows):6}")
        return
    if line.startswith(".schema"):
        name = line[len(".schema"):].strip()
        names = [name] if name else COLUMNS
        for table in names:
            if table in COLUMNS:
                print(table, " | ".join(tables[table]["columns"]))
            else:
                print("Нет такой таблицы. Введи .tables")
        return

    # База живёт ровно один запрос. Сервер определяет видимые поля и строки.
    with closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
        db.execute("PRAGMA temp_store = MEMORY")
        db.execute("PRAGMA trusted_schema = OFF")
        for name, fields in COLUMNS.items():
            columns = fields.split()
            defs = [col + (" TEXT" if col in TEXT else " REAL" if col in REAL else " INTEGER")
                    for col in columns]
            db.execute(f"CREATE TABLE {name} ({', '.join(defs)})")
            marks = ", ".join("?" for _ in columns)
            db.executemany(f"INSERT INTO {name} VALUES ({marks})", tables[name]["rows"])
        db.execute("PRAGMA query_only = ON")
        db.set_authorizer(authorize)
        deadline = time.monotonic() + 3
        db.set_progress_handler(lambda: time.monotonic() > deadline, 2000)
        if line in COLUMNS:
            line = f"SELECT * FROM {line}"
        cursor = db.execute(line)
        if not cursor.description:
            raise sqlite3.DatabaseError("Ожидается SELECT")
        rows = cursor.fetchmany(21)
        print(" | ".join(cell(col[0]) for col in cursor.description))
        for row in rows[:20]:
            print(" | ".join(map(cell, row)))
        if not rows:
            print("Нет строк.")
        if len(rows) > 20:
            print("Первые 20 строк. Для остальных используй LIMIT и OFFSET.")


def main():
    if len(sys.argv) != 1 or not sys.stdin.isatty():
        raise ServiceError("Открой терминал и запусти ml_sql.py без аргументов.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            code = getpass.getpass("Личный код доступа (ввод скрыт) > ").strip()
        except (getpass.GetPassWarning, OSError):
            raise ServiceError("Невозможно скрыть ввод. Запусти программу в терминале.") from None
    run(code, ".tables")
    print("""
Данные с сервера MultiLingo. Каждая команда заново запрашивает доступные поля.
Хеши показаны для разрешённых учебных записей. Не публикуй их.
[скрыто, N знаков] означает ограничение доступа. NULL означает отсутствие значения.
.tables — список таблиц    .schema users — поля    users — строки    .quit — выход
Один запрос на строку. Примеры
SELECT id, learning_goal FROM users;
SELECT user_id, COUNT(*) FROM attempts GROUP BY user_id;
SELECT user_id, word, translation FROM cards ORDER BY user_id, word;
""")
    while True:
        line = input("SQL > ").strip()
        if line in (".quit", ".exit", "выход"):
            return
        if not line:
            continue
        try:
            run(code, line)
        except ServiceError as error:
            print(error)
        except (sqlite3.Error, OverflowError, UnicodeError) as error:
            print("Не удалось выполнить SELECT —", cell(error))


if __name__ == "__main__":
    try:
        main()
    except ServiceError as error:
        raise SystemExit(str(error)) from None
    except (EOFError, KeyboardInterrupt):
        print()
