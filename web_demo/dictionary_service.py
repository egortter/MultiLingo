"""Адаптер словаря Аяза. Каждый вызов выполняется в отдельном процессе.

Сохраняем отдельные файлы аккаунтов, в том числе созданные со старым
ограничением UNIQUE(word). Функции словаря выполняются вне процесса сайта.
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

    if action not in ("list", "add", "relative", "details", "cards", "answer"):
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
    from main import answer_card, get_cards, get_sentence_api, show_table
    from words import add_word
    from ai import get_meaning

    if action == "answer":
        level = request.get("level")
        if type(level) is not int or not 1 <= level <= 4:
            raise ValueError
        # Две вкладки могут одновременно прислать оценку одной карточки.
        # На VPS процессы службы разделяют эту блокировку до записи нового срока.
        with path.open("rb") as lock:
            if os.name == "posix":
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX)
            if not any(row["word"] == text for row in get_cards(uid)):
                return {"saved": False}
            answer_card(text, level, uid)
            return {"saved": True}

    def public_card(row):
        return {key: row[key] or "" for key in ("word", "translation", "meaning")}

    table = show_table(uid)
    saved = {row["word"].casefold(): public_card(row)
             for row in table["cards"] if row["user_id"] == uid}
    if action == "cards":
        return {"cards": [public_card(row) for row in get_cards(uid)], "total": len(saved)}

    candidates = {}
    for row in sorted(table["relatives"], key=lambda r: -float(r["frequency_rank"])):
        key = row["word"].casefold()
        if row["user_id"] == uid and key not in saved and key not in candidates:
            candidates[key] = {"word": row["word"], "frequency_rank": row["frequency_rank"]}
    if action == "list":
        return {"cards": list(saved.values()), "relatives": list(candidates.values())}

    card = saved.get(text.casefold())
    candidate = candidates.get(text.casefold())
    if action in ("relative", "details") and not (card or candidate):
        return {"error": "missing"}
    if action == "details":
        # В relatives есть только слово и частотность. Просмотр не добавляет слово.
        word = (card or candidate)["word"]
        entry = card or {"word": word, "translation": translate(word), "meaning": get_meaning(word)}
        return {**entry, "example": get_sentence_api(word)}

    if card:
        return {"added": False, "card": card}
    word = candidate["word"] if action == "relative" else text
    add_word(word, uid)
    added = next(row for row in show_table(uid)["cards"]
                 if row["user_id"] == uid and row["word"] == word)
    return {"added": True, "card": public_card(added)}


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
