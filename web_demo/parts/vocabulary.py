"""Личный словарь гостя. Идентификатор назначает сервер сайта."""
from functools import lru_cache
import json
import os
from pathlib import Path
from secrets import token_hex
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore, Lock

WORKER = Path(__file__).resolve().parents[1] / "dictionary_service.py"
RUN = token_hex(12)
_slots = BoundedSemaphore(3)
_writers = [Lock() for _ in range(32)]


class Unavailable(RuntimeError):
    pass


class Busy(Unavailable):
    pass


@lru_cache(maxsize=1)
def _local():
    return TemporaryDirectory(prefix="multilingo-words-")


def _call(action, user_id, text=""):
    payload = json.dumps({"user": user_id, "run": RUN, "action": action, "text": text}).encode() + b"\n"
    if not _slots.acquire(blocking=False):
        raise Busy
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
        if "error" in result:
            raise Unavailable
        return result
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise Unavailable from error
    finally:
        _slots.release()


def get_words(user_id):
    return _call("list", user_id)


def add_word(word, user_id):
    lock = _writers[user_id % len(_writers)]
    if not lock.acquire(blocking=False):
        raise Busy
    try:
        return _call("add", user_id, word.lower())
    finally:
        lock.release()


def translate(text, user_id):
    return _call("translate", user_id, text)
