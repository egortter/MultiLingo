import json
import logging

from cloud_ru import ask

logger = logging.getLogger(__name__)


def correct_the_mistake(level: str, grammar_topic: str) -> dict | None:
    """Упражнение: исправить грамматическую ошибку в предложении."""
    prompt = (
        f"Сделай упражнение по английской грамматике для уровня {level}. "
        f"Тема: {grammar_topic}. "
        f"Напиши предложение с ОДНОЙ грамматической ошибкой, связанной с темой. "
        f"Верни ответ в формате JSON, где есть следующие ключи: "
        f"sentence_with_error (предложение с ошибкой), "
        f"correct_sentence (правильное предложение), "
        f"translation (перевод правильного предложения на русский), "
        f"error_explanation (объяснение ошибки на русском)."
    )

    try:
        response = json.loads(ask(prompt))
    except json.JSONDecodeError:
        logger.warning("correct_the_mistake: LLM вернула не JSON")
        return None

    response["item_type"] = "grammar"
    response["item_key"] = grammar_topic

    return {"type": "correct_the_mistake", "data": response}


def choose_the_correct_sentence(level: str, grammar_topic: str) -> dict | None:
    """Упражнение: выбрать грамматически правильное предложение из трёх."""
    prompt = (
        f"Сделай упражнение по английской грамматике для уровня {level}. "
        f"Тема: {grammar_topic}. "
        f"Напиши три самостоятельных предложения на английском на тему {grammar_topic}: "
        f"одно грамматически правильное и два с типичными ошибками по этой теме "
        f"(ошибки должны быть реалистичными для ученика уровня {level}, "
        f"а не опечатками). "
        f"Верни ответ в формате JSON, где есть следующие ключи: "
        f"sentences (список из 3 предложений в случайном порядке), "
        f"translation (перевод правильного предложения на русский), "
        f"answer (индекс правильного предложения в списке sentences), "
        f"explanation (краткое объяснение на русском, почему остальные два предложения неверны)."
    )

    try:
        response = json.loads(ask(prompt))
    except json.JSONDecodeError:
        logger.warning("choose_the_correct_sentence: LLM вернула не JSON")
        return None

    response["item_type"] = "grammar"
    response["item_key"] = grammar_topic

    return {"type": "choose_the_correct_sentence", "data": response}


def put_into_the_correct_form(level: str, grammar_topic: str) -> dict | None:
    prompt = (
        f"Сделай упражнение по английской грамматике для уровня {level}. "
        f"Тема: {grammar_topic}. "
        f"Напиши предложение на английском на тему {grammar_topic}: "
        f"одно грамматически правильное и два с типичными ошибками по этой теме "
        f"(ошибки должны быть реалистичными для ученика уровня {level}, "
        f"а не опечатками). "
        f"Верни ответ в формате JSON, где есть следующие ключи: "
        f"sentence (должно быть записано с пропуском), "
        f"words (те, из которых нужно поставить правильную форму), "
        f"translation of the sentence "
        f"correct sentence (без пропуска)."
    )

    try:
        response = json.loads(ask(prompt))
    except json.JSONDecodeError:
        logger.warning("choose_the_correct_sentence: LLM вернула не JSON")
        return None

    response["item_type"] = "grammar"
    response["item_key"] = grammar_topic

    return {"type": "put_into_the_correct_form", "data": response}