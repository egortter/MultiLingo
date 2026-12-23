import json
import logging

from cloud_ru import ask

logger = logging.getLogger(__name__)


def choose_the_best_headline(words: list[dict], level: str, topic: str) -> dict | None:
    """Упражнение: выбрать лучший заголовок для текста."""
    if not words or len(words) < 3:
        return None

    word_keys = [w["item_key"] for w in words]

    prompt = (
        f"Сделай упражнение по английскому для уровня {level}. "
        f"Тема: {topic}. "
        f"Напиши короткий текст (40-60 слов) на английском, "
        f"используя слова: {', '.join(word_keys)}. "
        f"Придумай 4 возможных заголовка к тексту, но правильный только один. "
        f"Верни ответ в формате JSON, где есть следующие ключи: "
        f"text (текст на английском), "
        f"translation (перевод текста на русский), "
        f"headlines (список из 4 заголовков в случайном порядке), "
        f"correct_headline_index (индекс правильного заголовка в списке headlines)."
    )

    try:
        response = json.loads(ask(prompt))
    except json.JSONDecodeError:
        logger.warning("choose_the_best_headline: LLM вернула не JSON")
        return None

    response["item_type"] = "topic"
    response["item_key"] = topic

    return {"type": "choose_the_best_headline", "data": response}


def choose_the_correct_statements(words: list[dict], level: str, topic: str) -> dict | None:
    """Упражнение: отметить все верные утверждения о тексте."""
    if not words or len(words) < 3:
        return None

    word_keys = [w["item_key"] for w in words]

    prompt = (
        f"Сделай упражнение по английскому для уровня {level}. "
        f"Тема: {topic}. "
        f"Напиши короткий текст (40-60 слов) на английском, "
        f"используя слова: {', '.join(word_keys)}. "
        f"Напиши 5 утверждений о тексте, где правильными будут только 2-3. "
        f"Верни ответ в формате JSON, где есть следующие ключи: "
        f"text (текст на английском), "
        f"translation (перевод текста на русский), "
        f"statements (список из 5 утверждений в случайном порядке), "
        f"answers (список из 5 значений 0 или 1, где 1 означает, "
        f"что соответствующее утверждение верно, в том же порядке, что и statements)."
    )

    try:
        response = json.loads(ask(prompt))
    except json.JSONDecodeError:
        logger.warning("choose_the_correct_statements: LLM вернула не JSON")
        return None

    response["item_type"] = "topic"
    response["item_key"] = topic

    return {"type": "choose_the_correct_statements", "data": response}