"""Адаптер словаря Аяза. Каждый вызов выполняется в отдельном процессе.

Общую БД открывает только сайт. Процесс с доступом к моделям получает
снимок слов одного ученика через локальный сокет. Рабочая копия живёт в ОЗУ.
"""
from contextlib import closing
from functools import partial
import json
import math
import os
from pathlib import Path
import re
import signal
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def handle(request, directory):
    if request.get("run") != "shared":
        return process(request, directory)
    # Отдельный процесс на запрос. Именованная база в памяти нужна потому,
    # что функции Аяза каждый раз открывают и закрывают своё соединение.
    connect = partial(sqlite3.connect, "file:words?mode=memory&cache=shared", uri=True)
    with closing(connect()) as snapshot:
        return process(request, directory, snapshot, connect)


def prepare(db, uid, seed=True):
    # db_Vocabulary.init() при каждом создании временной базы вызывает ИИ
    # для apple. Чтение и выставление оценок должны работать без сети.
    from parts import word_store
    db.execute("CREATE TABLE users (id INTEGER PRIMARY KEY)")
    db.execute("INSERT INTO users VALUES (?)", (uid,))
    word_store.initialize(db)
    if seed:
        db.execute("""INSERT INTO relatives(user_id,word,meaning,translation,frequency_rank)
                      VALUES (?, 'apple', 'A round fruit that grows on a tree.', 'яблоко', 100)""", (uid,))


def has_details(row):
    return row and all(isinstance(row.get(k), str) and row[k].strip() not in ("", "-")
                       for k in ("meaning", "translation"))


def process(request, directory, snapshot=None, connect=None):
    uid, run, action, text = (request[key] for key in ("user", "run", "action", "text"))
    if not (type(uid) is int and 0 < uid < 2**63):
        raise ValueError
    if run == "shared":
        if snapshot is None:
            raise ValueError
    elif not re.fullmatch("[0-9a-f]{24}", run):
        raise ValueError
    if not isinstance(text, str) or len(text) > 240:
        raise ValueError

    # Импорты внутри vocabulary рассчитаны на запуск из этого каталога.
    sys.path[:0] = [str(ROOT / "vocabulary"), str(ROOT), str(ROOT / "web_demo")]
    from ai import translate
    if action == "translate":
        return {"translation": translate(text)}

    if action not in ("list", "remove", "hidden", "add", "relative", "details", "definition", "cards", "answer"):
        raise ValueError
    if action == "add" and not (len(text) <= 64 and re.fullmatch(r"[a-z]+(?:['-][a-z]+)*", text)):
        raise ValueError

    import db_Vocabulary as db
    if snapshot is not None:
        db.get_conn = connect
        with snapshot:
            prepare(snapshot, uid, not (request["cards"] or request["relatives"]))
            snapshot.executemany(
                "INSERT INTO cards VALUES (NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(uid, *row) for row in request["cards"]])
            snapshot.executemany(
                "INSERT INTO relatives(user_id, word, frequency_rank, meaning, translation) VALUES (?, ?, ?, ?, ?)",
                [(uid, *row) for row in request["relatives"]])
    else:
        # Привязываем соединение до импорта функций, которые используют from db import get_conn.
        # Файл dictionary.db из репозитория не открывается.
        path = directory / f"{run}-{uid}.sqlite3"
        if path.is_symlink():
            raise ValueError("Unexpected dictionary path")
        if not path.exists():
            # Параллельное открытие списка не должно получить наполовину созданную БД.
            with tempfile.TemporaryDirectory(dir=directory) as folder:
                fresh = Path(folder) / "new.sqlite3"
                with closing(sqlite3.connect(fresh)) as guest, guest:
                    prepare(guest, uid)
                fresh.chmod(0o600)
                try:
                    os.link(fresh, path)
                except FileExistsError:
                    pass
        db.get_conn = partial(sqlite3.connect, path, timeout=10)
    from parts import word_store
    if action in ("remove", "hidden"):
        with closing(db.get_conn()) as conn:
            if action == "remove":
                return word_store.delete_cards_api(conn, uid, text)
            return {"words": sorted(word_store.hidden_words(conn, uid))}

    from main import answer_card, get_cards, get_level_api, get_sentence_api, show_table
    from words import add_word
    from ai import get_everything, get_frequency
    from cloud_ru import CloudError
    from requests import RequestException

    def lookup(word):
        info = get_everything(word)
        rank = get_frequency(word)
        if not has_details(info) or not math.isfinite(rank) or not 0 <= rank <= 100:
            raise ValueError("Invalid word data")
        return {"word": word, "meaning": info["meaning"], "translation": info["translation"],
                "frequency_rank": rank}

    if action == "answer":
        level = request.get("level")
        if type(level) is not int or not 1 <= level <= 4:
            raise ValueError
        if not any(row["word"] == text for row in get_cards(uid)):
            return {"saved": False}
        answer_card(text, level, uid)
        result = {"saved": True}
        if snapshot is not None:
            review = snapshot.execute(
                "SELECT easy_factor, repetitions, interval, reviewed_at, next_due_at "
                "FROM cards WHERE user_id=? AND word=?", (uid, text)).fetchone()
            result["_change"] = {"review": review}
        return result

    def changes(result, added=None):
        if snapshot is None:
            return result
        # Возвращаем стартовые слова при первом открытии и новые рекомендации
        # после добавления. Сайт сам привязывает изменения к сеансу.
        if added or not (request["cards"] or request["relatives"]):
            known = {row[0] for row in request["relatives"]}
            rows = snapshot.execute("SELECT word, frequency_rank, meaning, translation FROM relatives WHERE user_id=?", (uid,))
            result["_change"] = {"relatives": [row for row in rows if row[0] not in known]}
            if added:
                result["_change"]["rank"] = added["frequency_rank"]
        return result

    def public_card(row):
        return {"word": row["word"], "translation": row["translation"] or "",
                "meaning": row["meaning"] or "", "level": get_level_api(row["word"])}

    table = show_table(uid)
    saved = {word_store.word_key(row["word"]): row
             for row in table["cards"] if row["user_id"] == uid}
    if action == "cards":
        return changes({"cards": [public_card(row) for row in get_cards(uid)], "total": len(saved)})

    with closing(db.get_conn()) as conn:
        hidden = word_store.hidden_words(conn, uid)
        if action == "add" and word_store.word_key(text) in hidden:
            row = conn.execute("""
                SELECT word, meaning, translation, frequency_rank FROM cards
                WHERE user_id=? AND replace(word, '’', char(39))=? COLLATE NOCASE AND easy_factor>=1e9
            """, (uid, text)).fetchone()
            if row is None:
                return {"error": "missing"}
            info = dict(zip(("word", "meaning", "translation", "frequency_rank"), row))
            if not has_details(info):
                info = lookup(info["word"])
            restored = {"added": True, "card": public_card(info)}
            if snapshot is not None:
                restored["_change"] = {"restore": True, "rank": info["frequency_rank"]}
            else:
                with conn:
                    restored["added"] = word_store.restore(conn, uid, info, info["frequency_rank"])
            return restored

    candidates = {}
    for row in sorted(table["relatives"], key=lambda r: -float(r["frequency_rank"])):
        key = word_store.word_key(row["word"])
        if row["user_id"] == uid and key not in hidden and key not in saved and key not in candidates:
            entry = dict(row)
            if not has_details(row):
                entry.update(meaning="", translation="")
            candidates[key] = entry
    if action == "list":
        listing = [{**public_card(row), "easy_factor": row["easy_factor"]} for row in saved.values()]
        suggestions = [{**public_card(row), "frequency_rank": row["frequency_rank"]}
                       for row in candidates.values()]
        return changes({"cards": listing, "relatives": suggestions})

    card = saved.get(word_store.word_key(text))
    candidate = candidates.get(word_store.word_key(text))
    if action in ("relative", "details", "definition") and not (card or candidate):
        return {"error": "missing"}
    if action in ("details", "definition"):
        entry = card or candidate
        word = entry["word"]
        result = public_card(entry)
        if candidate and not card and not has_details(candidate):
            fresh = lookup(word)
            result = public_card(fresh)
            values = [fresh["meaning"], fresh["translation"], fresh["frequency_rank"]]
            if snapshot is not None:
                result["_change"] = {"definition": values}
            else:
                with closing(db.get_conn()) as guest, guest:
                    guest.execute("UPDATE relatives SET meaning=?, translation=?, frequency_rank=? "
                                  "WHERE user_id=? AND word=?", (*values, uid, word))
        if action == "details":
            result["example"] = get_sentence_api(word)
        return result

    if card:
        return {"added": False, "card": public_card(card)}
    word = candidate["word"] if candidate else text
    info = candidate if has_details(candidate) else lookup(word)
    try:
        # Передаём готовую тройку, в том числе когда слово уже было в рекомендациях.
        add_word(word, uid, info["meaning"], info["translation"], info["frequency_rank"])
    except (CloudError, RequestException):
        # В этой ветке add_word обращается к сети только за рекомендациями.
        # Основные поля уже проверены. Сайт запишет их обычной транзакцией.
        if snapshot is None:
            raise
        print("Dictionary: recommendations unavailable", file=sys.stderr)
        return {"added": True, "card": public_card(info), "_change": {"rank": info["frequency_rank"]}}
    added = next(row for row in show_table(uid)["cards"]
                 if row["user_id"] == uid and row["word"] == word)
    return changes({"added": True, "card": public_card(added)}, added)


def reply(raw, directory):
    # Внутри add_word есть несколько сетевых запросов, в том числе без таймаута.
    if hasattr(signal, "alarm"):
        signal.alarm(80)
    try:
        result = handle(json.loads(raw), directory)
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

    # Загружаем частотный словарь один раз. Дочерние процессы разделяют
    # его страницы памяти, а привязка SQLite остаётся внутри каждого запроса.
    from wordfreq import zipf_frequency
    zipf_frequency("the", "en")

    class Connection(socketserver.StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(4)
            self.wfile.write(reply(self.rfile.readline(4 * 1024 * 1024), directory))

    class Server(socketserver.ForkingMixIn, socketserver.UnixStreamServer):
        max_children = 4

        def verify_request(self, client, address):
            _, uid, _ = struct.unpack("3i", client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            try:
                return pwd.getpwuid(uid).pw_name == "multilingo-web"
            except KeyError:
                return False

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
        sys.stdout.buffer.write(reply(sys.stdin.buffer.readline(4 * 1024 * 1024), Path(sys.argv[1])))
