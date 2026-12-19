"""Доступ к учебному серверу. В файле группы нет ключа Cloud.ru."""
import json
import os
import re
import ssl
import zipfile
import zlib
from http.client import HTTPException, HTTPSConnection
from pathlib import Path


class CloudError(RuntimeError):
    """Проблема с настройкой, сетью или ответом модели."""


PROFILE = Path(__file__).with_name("multilingo.access")


def profile_path():
    value = os.getenv("MULTILINGO_ACCESS_FILE")
    if value:
        return Path(value).expanduser()
    root = PROFILE.parent.parent
    for candidate in (PROFILE, root / PROFILE.name, root / "MultiLingo-Access.zip"):
        if candidate.is_file():
            return candidate
    return PROFILE


def missing_access():
    if os.getenv("MULTILINGO_ACCESS_FILE"):
        return "Не найден файл из MULTILINGO_ACCESS_FILE. Проверь путь или убери эту переменную."
    return (
        "Нет доступа группы. Попроси у преподавателя готовый файл multilingo.access. "
        "Заполнять его не нужно. Скопируй файл рядом с main.py или в cloud_ru. "
        "Подойдёт и MultiLingo-Access.zip рядом с main.py без распаковки. "
        "Проверка — python -m cloud_ru --status. Пример без сети — python -m cloud_ru --demo."
    )


def _read_profile(path):
    if path.suffix.lower() != ".zip":
        return path.read_text(encoding="utf-8-sig")
    # Читаем ровно один файл в памяти, не распаковываем архив на диск.
    if path.stat().st_size > 65536:
        raise ValueError
    with zipfile.ZipFile(path) as archive:
        if archive.namelist() != ["cloud_ru/multilingo.access"]:
            raise ValueError
        info = archive.infolist()[0]
        if (info.file_size > 16384 or info.flag_bits & 1
                or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
            raise ValueError
        return archive.read(info).decode("utf-8-sig")


def configured():
    return profile_path().is_file()


def _connection():
    path = profile_path()
    try:
        data = json.loads(_read_profile(path))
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
    except FileNotFoundError:
        raise CloudError(missing_access()) from None
    except (OSError, ValueError, TypeError, KeyError, zipfile.BadZipFile, zlib.error, RuntimeError):
        raise CloudError(
            f"Не удалось прочитать {path.name}. Замени его исходным файлом от преподавателя. "
            "Создавать и заполнять файл вручную не нужно."
        ) from None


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
                401: "Сервер отклонил доступ. Получи у преподавателя свежий файл группы.",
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
