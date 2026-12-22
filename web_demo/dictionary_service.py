"""Адаптер словаря Аяза. Каждый вызов выполняется в отдельном процессе.

У словаря свои main, app и db, одно имя файла SQLite и UNIQUE(word).
Не импортируем его в процесс сайта и даём каждому ученику отдельную БД.
"""
from functools import partial
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def handle(request, directory, accounts=None):
    uid, run, action, text = (request[key] for key in ("user", "run", "action", "text"))
    if not (type(uid) is int and 0 < uid < 2**63):
        raise ValueError
    if run == "account":
        if accounts is None:
            raise ValueError("Persistent storage not configured")
        directory = accounts
    elif not re.fullmatch("[0-9a-f]{24}", run):
        raise ValueError
    if not isinstance(text, str) or len(text) > 240:
        raise ValueError

    # Импорты внутри vocabulary рассчитаны на запуск из этого каталога.
    sys.path[:0] = [str(ROOT / "vocabulary"), str(ROOT)]
    from ai import translate
    if action == "translate":
        return {"translation": translate(text)}

    if action not in ("list", "add"):
        raise ValueError
    if action == "add" and not (len(text) <= 64 and re.fullmatch(r"[a-z]+(?:['-][a-z]+)*", text)):
        raise ValueError

    import db
    # Привязываем соединение до импорта функций, которые используют from db import get_conn.
    # Файл dictionary.db из репозитория не открывается.
    path = directory / f"{run}-{uid}.sqlite3"
    if path.is_symlink():
        raise ValueError("Unexpected dictionary path")
    if not path.exists():
        # Параллельное открытие списка не должно получить наполовину созданную БД.
        with tempfile.TemporaryDirectory(dir=directory) as folder:
            fresh = Path(folder) / "new.sqlite3"
            db.get_conn = partial(sqlite3.connect, fresh, timeout=10)
            db.init(uid)
            fresh.chmod(0o600)
            try:
                os.link(fresh, path)
            except FileExistsError:
                pass
    db.get_conn = partial(sqlite3.connect, path, timeout=10)
    from main import show_table
    from words import add_word

    def cards():
        return [{field: row[field] or "" for field in ("word", "meaning", "translation")}
                for row in show_table(uid)["cards"] if row["user_id"] == uid]

    rows = cards()
    if action == "list":
        return {"cards": rows}
    for row in rows:
        if row["word"] == text:
            return {"added": False, "card": row}
    add_word(text, uid)
    card = next(row for row in cards() if row["word"] == text)
    return {"added": True, "card": card}


def reply(raw, directory, accounts=None):
    # Внутри add_word есть несколько сетевых запросов, в том числе без таймаута.
    if hasattr(signal, "alarm"):
        signal.alarm(80)
    try:
        result = handle(json.loads(raw), directory, accounts)
    except Exception as error:
        # Не отправляем внутренние адреса, подробности запроса и пути к базе.
        print("Dictionary:", type(error).__name__, file=sys.stderr)
        result = {"error": "unavailable"}
    return json.dumps(result, ensure_ascii=False).encode() + b"\n"


def serve():
    """На Linux только локальный процесс сайта может обращаться к сокету."""
    import pwd
    import socket
    import socketserver
    import struct

    class Connection(socketserver.StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(4)
            self.wfile.write(reply(self.rfile.readline(2048), directory, accounts))

    class Server(socketserver.ForkingMixIn, socketserver.UnixStreamServer):
        max_children = 4

        def verify_request(self, client, address):
            _, uid, _ = struct.unpack("3i", client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            try:
                return pwd.getpwuid(uid).pw_name == "multilingo-web"
            except KeyError:
                return False

    accounts = Path(os.environ["STATE_DIRECTORY"]).resolve(strict=True)
    path = Path(os.environ["RUNTIME_DIRECTORY"]) / "words.sock"
    path.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory() as work, Server(str(path), Connection) as server:
        directory = Path(work)
        path.chmod(0o666)  # DynamicUser после перезапуска может получить другой uid.
        server.serve_forever()


if __name__ == "__main__":
    if sys.argv[1:] == ["--serve"]:
        serve()
    else:
        sys.stdout.buffer.write(reply(sys.stdin.buffer.readline(2048), Path(sys.argv[1])))
