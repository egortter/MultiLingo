"""Клиент GigaChat через Cloud.ru для локальных экспериментов."""

from . import access
from .client import CloudError, ask, check_price

__all__ = ["CloudError", "ask", "check_price", "is_configured"]


def is_configured():
    """Облачные запросы включены по умолчанию. Сеть здесь не используется."""
    return access.configured()
