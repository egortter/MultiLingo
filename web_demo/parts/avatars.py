"""Доступность персонажей по текущему уровню в анкете."""
from fastapi import HTTPException

LEVELS = ("A1", "A2", "B1", "B2", "C1", "C2")
MIN_LEVEL = {
    "mochi": "A1", "sprout": "A1", "maple": "A1",
    "glow": "A2", "misty": "B1", "ember": "B2", "nova": "C1", "halo": "C2",
}


def available(avatar, level):
    # В старых анкетах уровень был свободным текстом.
    current = level if level in LEVELS else "A1"
    return avatar in MIN_LEVEL and LEVELS.index(MIN_LEVEL[avatar]) <= LEVELS.index(current)


def check_choice(avatar, level):
    if not available(avatar, level):
        raise HTTPException(422, "This avatar is not available at your English level.")


def visible(avatar, level):
    # Пересдача теста меняет уровень напрямую. Сохранённый выбор не стираем.
    return {"avatar": avatar} if available(avatar, level) else {}
