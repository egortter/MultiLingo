"""Личный словарь. Идентификатор назначает сервер сайта."""
from concurrent.futures import Future
from functools import lru_cache
import json
import os
from pathlib import Path
from secrets import token_hex
import socket
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore, Lock

from parts import word_store

WORKER = Path(__file__).resolve().parents[1] / "dictionary_service.py"
RUN = token_hex(12)
_slots = BoundedSemaphore(3)
# Один из четырёх процессов службы оставляем для чтения и оценок.
_quick = BoundedSemaphore(1)
_pending = {}
_guard = Lock()


class MissingWord(RuntimeError):
    pass


class Unavailable(RuntimeError):
    pass


class Busy(Unavailable):
    pass


@lru_cache(maxsize=1)
def _local():
    return TemporaryDirectory(prefix="multilingo-words-")


def _scope():
    # При входе используем тот же файл, что и у accounts. При проверке сайта
    # путь ведёт во временный каталог, вне папки с рабочими данными.
    if os.getenv("MULTILINGO_ACCOUNT_MODE") == "1" and _account_path():
        return "account"
    return RUN


def _account_path():
    return os.getenv("ENGLISH_APP_DB_PATH") or os.getenv("MULTILINGO_DB_PATH")


def _call(action, user_id, text="", level=None):
    request = {"user": user_id, "run": _scope(), "action": action, "text": text, "level": level}
    if request["run"] == "account" and action != "translate":
        try:
            result = word_store.dispatch(_account_path(), request, _invoke)
            if result.get("error") == "missing":
                raise MissingWord
            return result
        except (sqlite3.Error, OSError) as exc:
            raise Unavailable from exc
    if action == "translate":
        request["run"] = RUN
    return _invoke(request)


def _invoke(request):
    payload = json.dumps(request, ensure_ascii=False).encode() + b"\n"
    if len(payload) > 4 * 1024 * 1024:
        raise Unavailable
    action = request["action"]
    slots = _slots
    if not slots.acquire(blocking=False):
        if action not in ("list", "cards", "answer", "remove", "hidden") or not _quick.acquire(blocking=False):
            raise Busy
        slots = _quick
    try:
        address = os.getenv("MULTILINGO_WORDS_SOCKET")
        if address:
            with socket.socket(socket.AF_UNIX) as channel:
                channel.settimeout(85)
                channel.connect(address)
                channel.sendall(payload)
                with channel.makefile("rb") as stream:
                    raw = stream.readline(4 * 1024 * 1024)
        else:
            raw = subprocess.run(
                [sys.executable, "-I", "-B", str(WORKER), _local().name],
                input=payload, stdout=subprocess.PIPE, timeout=85, check=True,
            ).stdout
        result = json.loads(raw)
        if result.get("error") == "missing":
            raise MissingWord
        if "error" in result:
            raise Unavailable
        return result
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise Unavailable from error
    finally:
        slots.release()


def get_words(user_id):
    return _call("list", user_id)


def hidden_words(user_id):
    if _scope() != "account" and not os.getenv("MULTILINGO_WORDS_SOCKET"):
        if not (Path(_local().name) / f"{RUN}-{user_id}.sqlite3").exists():
            return set()
    return set(_call("hidden", user_id)["words"])


def remove_word(word, user_id):
    result = _call("remove", user_id, word)
    if not result.get("removed"):
        raise MissingWord
    _cached_details.cache_clear()
    return result


def add_word(word, user_id, *, relative=False):
    word = word.lower()
    # Повтор того же слова из другой вкладки ждёт результат первого запроса.
    # Ожидание не занимает второй слот службы словаря.
    with _guard:
        existing = _pending.get(user_id)
        if existing is None:
            result = Future()
            _pending[user_id] = (word, result)
        elif existing[0] != word:
            raise Busy
    if existing is not None:
        return {**existing[1].result(), "added": False}
    try:
        response = _call("relative" if relative else "add", user_id, word)
        result.set_result(response)
        return response
    except Exception as error:
        result.set_exception(error)
        raise
    finally:
        with _guard:
            del _pending[user_id]


def translate(text, user_id):
    return _call("translate", user_id, text)


class _IncompleteExample(Exception):
    """Отдадим имеющуюся часть ответа один раз. lru_cache не сохраняет исключения."""

    def __init__(self, result):
        self.result = result


@lru_cache(maxsize=512)
def _cached_details(word, user_id, include_example):
    if not include_example:
        return _call("definition", user_id, word)
    result = _call("details", user_id, word)
    example = result.get("example")
    if not isinstance(example, dict) or not all(
        isinstance(example.get(lang), str) and example[lang].strip() for lang in ("en", "ru")
    ):
        raise _IncompleteExample(result)
    return result


def details(word, user_id, include_example=True):
    try:
        result = _cached_details(word, user_id, include_example)
    except _IncompleteExample as partial:
        result = partial.result
    # Генерация примера могла завершиться после удаления из другой вкладки.
    if word_store.word_key(word) in hidden_words(user_id):
        raise MissingWord
    return result


def cards(user_id):
    return _call("cards", user_id)


def answer_card(word, level, user_id):
    return _call("answer", user_id, word, level)
