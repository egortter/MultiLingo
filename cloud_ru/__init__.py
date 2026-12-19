"""Клиент GigaChat через Cloud.ru для локальных экспериментов."""

import os

from . import access
from .client import CloudError, ask, check_price

__all__ = ["CloudError", "ask", "check_price", "is_configured"]


def is_configured():
    """Есть личный ключ или файл группы. Сеть не используется."""
    return bool(os.getenv("CLOUD_RU_API_KEY", "").strip()) or access.configured()
