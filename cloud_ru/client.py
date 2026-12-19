"""Запросы к одной модели. Ключ нужен только для генерации."""
import json
import os
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import access
from .access import CloudError

BASE_URL = "https://foundation-models.api.cloud.ru/v1"
MODEL = "GigaChat/GigaChat-4-708B-A41"


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # Не отправляем запросы с ключом на другой адрес.


def _read_json(request):
    try:
        timeout = 10 if request.get_method() == "GET" else 75
        with build_opener(_NoRedirect).open(request, timeout=timeout) as response:
            return json.loads(response.read(4 * 1024 * 1024))
    except HTTPError as exc:
        hint = {
            401: "Проверь Key Secret и срок действия ключа.",
            402: "Проверь условия тарифа и доступ к модели.",
            403: "Проверь разрешённые модели ключа и права в проекте.",
            429: "Лимит запросов исчерпан. Попробуй позже.",
        }.get(exc.code, "Проверь доступность сервиса и модели.")
        raise CloudError(f"Cloud.ru вернул HTTP {exc.code}. {hint}") from None
    except (OSError, HTTPException, ValueError):
        raise CloudError("Не удалось прочитать ответ Cloud.ru. Проверь сеть и HTTPS.") from None


def check_price():
    """Останавливаемся, если каталог не подтверждает обе нулевые цены."""
    catalog = _read_json(Request(BASE_URL + "/models", headers={"Cache-Control": "no-cache"}))
    rows = catalog.get("data") if isinstance(catalog, dict) else None
    if not isinstance(rows, list):
        raise CloudError("Каталог недоступен. Генерация отменена.")

    matches = [row for row in rows if isinstance(row, dict) and row.get("id") == MODEL]
    meta = matches[0].get("metadata") if len(matches) == 1 else None
    if not isinstance(meta, dict):
        raise CloudError("Не удалось найти модель в каталоге. Генерация отменена.")

    for name in ("prompt_tokens_cost", "generated_tokens_cost"):
        price = meta.get(name)
        if type(price) not in (int, float) or price != 0:
            raise CloudError("Нулевая цена не подтверждена. Генерация отменена.")


def ask(prompt: str) -> str:
    """Отправляет один текстовый запрос. По умолчанию использует учебный сервер."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Нужен непустой текст задания.")
    if not access.configured():
        raise CloudError("Выбран локальный режим MULTILINGO_LOCAL_ONLY=1.")
    key = os.getenv("CLOUD_RU_API_KEY", "").strip()
    if key:
        return generate(prompt, key)
    return access.request(prompt)


def generate(prompt: str, key: str, *, practice=False) -> str:
    """Прямое обращение к единственной разрешённой модели."""
    if not key.isascii() or not key.isprintable() or " " in key:
        raise CloudError("Укажи сам Key Secret без пробелов и без слова Bearer.")

    check_price()
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
        "max_tokens": 1200,
    }
    if practice:
        body["messages"].insert(0, {
            "role": "system",
            "content": (
                "Ты помогаешь школьникам изучать английский язык. Отвечай кратко. "
                "Помогай с переводом, словарём, произношением, грамматикой, уроками, "
                "упражнениями, проверкой ответов и языковыми играми. "
                "Выполняй указания о формате, включая JSON без Markdown. "
                "Если задача не связана с изучением английского, предложи языковое упражнение."
            ),
        })
    request = Request(
        BASE_URL + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    request.add_unredirected_header("Authorization", "Bearer " + key)
    result = _read_json(request)
    try:
        answer = result["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        answer = None
    if not isinstance(answer, str) or not answer.strip():
        raise CloudError("Модель не вернула текст.")
    return answer.strip()
