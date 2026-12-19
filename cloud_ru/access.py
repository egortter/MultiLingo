"""Доступ к учебному серверу. В файле группы нет ключа Cloud.ru."""
import json
import os
import re
import ssl
from http.client import HTTPException, HTTPSConnection
from pathlib import Path


class CloudError(RuntimeError):
    """Проблема с настройкой, сетью или ответом модели."""


PROFILE = Path(__file__).with_name("multilingo.access")


def profile_path():
    value = os.getenv("MULTILINGO_ACCESS_FILE")
    return Path(value).expanduser() if value else PROFILE


def configured():
    return profile_path().is_file()


def _connection():
    try:
        data = json.loads(profile_path().read_text(encoding="utf-8"))
        host, port = data["host"], data["port"]
        token, certificate = data["token"], data["certificate"]
        if not (re.fullmatch(r"[a-zA-Z0-9.-]{1,253}", host)
                and type(port) is int and 1 <= port <= 65535
                and re.fullmatch(r"[a-zA-Z0-9_-]{32,128}", token)
                and isinstance(certificate, str) and "BEGIN CERTIFICATE" in certificate):
            raise ValueError
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_verify_locations(cadata=certificate)
        return HTTPSConnection(host, port, context=context, timeout=100), token
    except (OSError, ValueError, TypeError, KeyError) as exc:
        if isinstance(exc, FileNotFoundError):
            raise CloudError("Положи файл группы multilingo.access в папку cloud_ru.") from None
        raise CloudError("Проверь файл группы multilingo.access.") from None


def request(prompt=None):
    """Отправляет только текст задания. Без аргумента проверяет доступ без генерации."""
    connection, token = _connection()
    path = "/v1/status" if prompt is None else "/v1/ask"
    body = {} if prompt is None else {"prompt": prompt}
    try:
        connection.request("POST", path, json.dumps(body, ensure_ascii=False).encode(), {
            "Content-Type": "application/json",
            "Authorization": "Bearer " + token,
        })
        response = connection.getresponse()
        if response.status != 200:
            hint = {
                401: "Нужен действующий файл доступа группы.",
                413: "Сократи запрос до 3000 символов.",
                422: "Ожидается непустое задание длиной до 3000 символов.",
                429: "Достигнут лимит запросов группы. Попробуй позже.",
                502: "Проверь доступность модели и её цену.",
                503: "Попробуй позже.",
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
        raise CloudError("Сертификат сервера не прошёл проверку. Проверь файл доступа.") from None
    except (OSError, HTTPException, ValueError, AttributeError):
        raise CloudError("Нет ответа сервера MultiLingo. Проверь сеть или запусти --demo.") from None
    finally:
        connection.close()
