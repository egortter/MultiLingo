"""Запуск генератора Миланы с данными ровно одного ученика."""
import http.client
import json
import logging
import os
from pathlib import Path
import re
import socket
import sqlite3
import ssl
import time

from parts import lesson_source, lesson_tasks, word_store

log = logging.getLogger(__name__)
LEVELS = {"A1", "A2", "B1", "B2", "C1", "C2"}
INTERESTS = {"travel", "music", "film", "science", "games", "sport", "arts"}
GOALS = {"travel", "study", "friends", "work"}


def snapshot(db, user_id, *, hidden=None):
    """Отсекаем служебные lesson:101 и не держим БД сайта во время запроса к модели."""
    user = db.execute("SELECT english_level,learning_goal FROM users WHERE id=?", (user_id,)).fetchone()
    if not user:
        raise ValueError("Missing profile")
    if hidden is None:
        hidden = word_store.hidden_words(db, user_id)
    level, goal = user
    interests = db.execute("SELECT name,priority FROM interests WHERE user_id=? ORDER BY priority DESC",
                           (user_id,)).fetchall()
    due = db.execute("""
        SELECT item_type,item_key,display,priority,wrong_count FROM goals
        WHERE user_id=? AND status IN ('learning','needs_review')
          AND (next_review_at IS NULL OR julianday(next_review_at)<=julianday('now'))
          AND item_type IN ('topic','grammar','word') AND item_key NOT LIKE 'lesson:%'
        ORDER BY priority,wrong_count DESC LIMIT 50""", (user_id,)).fetchall()
    # Никаких логинов, имён, свободного текста анкеты и записей других учеников.
    copy = sqlite3.connect(":memory:")
    copy.row_factory = sqlite3.Row
    copy.executescript("""
        CREATE TABLE users(id,english_level,learning_goal);
        CREATE TABLE interests(user_id,name,priority);
        CREATE TABLE goals(user_id,item_type,item_key,display,priority,wrong_count,status,next_review_at);
    """)
    copy.execute("INSERT INTO users VALUES (?,?,?)", (1, level if level in LEVELS else "A1",
                                                       goal if goal in GOALS else "general English"))
    copy.executemany("INSERT INTO interests VALUES (1,?,?)",
                     [(k, p) for k, p in interests if k in INTERESTS])
    copy.executemany("INSERT INTO goals VALUES (1,?,?,?,?,?,'learning',NULL)", [
        (kind, key, display, priority, wrong) for kind, key, display, priority, wrong in due
        if re.fullmatch(r"[a-zA-Z][A-Za-z _'-]{0,46}", key)
        and not (kind == "word" and lesson_tasks.is_hidden_word(key, hidden))
        and re.fullmatch(r"[a-zA-Zа-яА-ЯёЁ ,_()'’-]{1,70}", display)
    ])
    copy.commit()
    return copy


class Unavailable(Exception):
    pass


def gateway(prompt):
    """На VPS соединение идёт через loopback с проверкой имени и сертификата учебного API."""
    if os.getenv("MULTILINGO_LOCAL_ONLY") == "1" or os.getenv("MULTILINGO_LOOPBACK_TEST") == "1":
        raise Unavailable("Offline")
    host, port = lesson_source.HOST, lesson_source.PORT
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_verify_locations(cadata=lesson_source.CA_CERT)
    local = (Path(__file__).resolve().parents[2] / ".auth-enabled").is_file()
    conn = http.client.HTTPSConnection(host, port, context=context, timeout=82)
    try:
        if local:
            sock = socket.create_connection(("127.0.0.1", port), timeout=82)
            conn.sock = context.wrap_socket(sock, server_hostname=host)
        conn.request("POST", "/v1/practice/ask", json.dumps({"prompt": prompt}, ensure_ascii=False).encode(),
                     {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise Unavailable(str(response.status))
        answer = json.loads(response.read(65536))["answer"]
        if not isinstance(answer, str) or not answer.strip() or len(answer) > 16000:
            raise Unavailable("Empty answer")
        return answer.strip()
    except (OSError, http.client.HTTPException, KeyError, ValueError, TypeError):
        raise Unavailable("Gateway unavailable") from None
    finally:
        conn.close()


def safe_task(function):
    def generate_task(*args):
        try:
            return function(*args)
        except (Unavailable, ValueError, TypeError, AttributeError, IndexError, KeyError):
            log.warning("Skipped invalid generated task %s", function.__name__)
            return None
    return generate_task


def vocabulary(items, count, hidden=()):
    """Проверяем список до запросов на генерацию упражнений."""
    if not isinstance(items, list):
        raise ValueError("Expected a word list")
    result = {}
    for pair in items:
        if not isinstance(pair, dict):
            continue
        try:
            word = lesson_tasks._word(pair.get("item_key"))
            translation = lesson_tasks._text(pair.get("display"), 70)
        except ValueError:
            continue
        if len(word) <= 48 and not lesson_tasks.is_hidden_word(word, hidden) and re.search("[А-Яа-яЁё]", translation):
            result.setdefault(word, {"item_key": word, "display": translation})
    if len(result) < min(5, count):
        raise ValueError("Insufficient vocabulary")
    return list(result.values())[:count]


def generate(get_connection, user_id, *, request=gateway):
    with get_connection() as db:
        hidden = word_store.hidden_words(db, user_id)
        profile = snapshot(db, user_id, hidden=hidden)

    deadline = time.monotonic() + 420
    failures = 0

    def ask(prompt):
        nonlocal failures
        as_json = "JSON" in prompt
        # Модель иногда буквально повторяет заглушки word1 и word2 из примера.
        # Отделяем запрос слов от заданий с числовыми индексами ответов.
        words = re.search(r"Сгенерируй (\d+) слов для уровня", prompt)
        if words:
            prompt = (prompt.partition("Верни JSON")[0].strip()
                      + " Верни только JSON-массив объектов с двумя строковыми полями. "
                      "item_key — настоящее английское слово по теме. "
                      "display — его перевод на русский язык кириллицей. "
                      "Пиши разные слова без нумерации, цифр, пропусков и обозначений полей в значениях.")
        elif as_json:
            prompt += "\nТолько валидный JSON, без Markdown. Все индексы с нуля, без повторов."
            if "explanation (" in prompt:
                prompt += (" В объяснении процитируй английское слово или фразу из упражнения, "
                           "которые иллюстрируют правило. Не ссылайся на номера вариантов.")
            if "лишнего слова" in prompt:
                prompt += " Если все слова подходят к теме, добавь одно лишнее из совершенно другой темы."
            if "example_text" in prompt:
                prompt = prompt.replace("описание задания на русском", "описание задания на простом английском")
        if len(prompt) > 3000 or failures >= 4 or time.monotonic() > deadline:
            raise Unavailable("Generation stopped")
        for attempt in range(2):
            try:
                raw = request(prompt)
                if as_json:
                    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.I)
                    obj = json.loads(raw)
                    if words:
                        obj = vocabulary(obj, int(words.group(1)), hidden)
                    elif not isinstance(obj, dict):
                        raise ValueError
                    elif hidden and isinstance(obj.get("words"), list) and any(
                        lesson_tasks.is_hidden_word(w, hidden) for w in obj["words"] if isinstance(w, str)
                    ):
                        # Например, для «лишнего слова» модель может выйти за пределы списка.
                        raise ValueError("Hidden vocabulary option")
                    raw = json.dumps(obj, ensure_ascii=False)
                elif not re.fullmatch("[a-zA-Z][a-zA-Z _'-]{0,58}", raw.strip()):
                    raise ValueError
                failures = 0
                return raw
            except (Unavailable, ValueError) as error:
                if words:
                    log.warning("Word list rejected (%s), attempt %d", type(error).__name__, attempt + 1)
                failures += 1
                if attempt or time.monotonic() > deadline or failures >= 4:
                    raise Unavailable("Could not generate item") from error
                time.sleep(4 if str(error) == "429" else 1)
        raise Unavailable("Could not generate item")

    try:
        return lesson_source.build(1, lambda: profile, ask, safe_task)
    finally:
        profile.close()
