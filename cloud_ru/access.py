"""Соединение с учебным API. Для запросов не требуется файл доступа."""
import json
import os
import ssl
from http.client import HTTPException, HTTPSConnection

from .endpoint import CA_CERT, HOST, PORT


class CloudError(RuntimeError):
    """Проблема с настройкой, сетью или ответом модели."""


def configured():
    """В локальном режиме словарь может по-прежнему использовать Qwen."""
    return os.getenv("MULTILINGO_LOCAL_ONLY") != "1"


def _connection():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_verify_locations(cadata=CA_CERT)
    return HTTPSConnection(HOST, PORT, context=context, timeout=100)


def request(prompt=None):
    """Без аргумента проверяет связь с сервером без обращения к модели."""
    if not configured():
        raise CloudError("Выбран локальный режим MULTILINGO_LOCAL_ONLY=1.")
    method = "status" if prompt is None else "ask"
    body = {} if prompt is None else {"prompt": prompt}
    connection = None
    try:
        connection = _connection()
        connection.request(
            "POST", "/v1/practice/" + method,
            json.dumps(body, ensure_ascii=False).encode("utf-8"),
            {"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        if response.status != 200:
            hint = {
                413: "Сократи запрос до 3000 символов.",
                422: "Ожидается непустое задание длиной до 3000 символов.",
                429: "Достигнут лимит учебных запросов. Попробуй позже.",
                502: "Генерация временно недоступна.",
                503: "Учебный режим сейчас недоступен. Спроси преподавателя.",
            }.get(response.status, "Проверь подключение.")
            raise CloudError(f"MultiLingo вернул HTTP {response.status}. {hint}")
        result = json.loads(response.read(65536))
        if prompt is None and result.get("ready") is True:
            return "Доступ к серверу MultiLingo подтверждён."
        answer = result.get("answer")
        if prompt is None or not isinstance(answer, str) or not answer.strip():
            raise ValueError
        return answer.strip()
    except ssl.SSLCertVerificationError:
        raise CloudError("Не удалось подтвердить сертификат сервера. Проверь дату и версию проекта.") from None
    except (OSError, HTTPException, ValueError, AttributeError):
        raise CloudError("Нет ответа сервера MultiLingo. Проверь сеть или запусти --demo.") from None
    finally:
        if connection is not None:
            connection.close()
