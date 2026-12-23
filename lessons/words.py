import json
import logging

from cloud_ru import ask

logger = logging.getLogger(__name__)


def choose_the_correct_word(words: list[dict], level: str, topic: str) -> dict | None:
    """Упражнение: выбрать правильное слово на место пропуска."""
    if not words or len(words) < 3:
        return None

    word_keys = [w["item_key"] for w in words]
    word_meanings = {w["item_key"]: w["display"] for w in words}

    prompt = (
        f"Сделай упражнение по английскому для уровня {level}. "
        f"Тема: {topic}. "
        f"Из этих слов выбери ОДНО как целевое: {word_keys}. "
        f"Их переводы: {word_meanings}. "
        f"Напиши предложение с пропуском вместо целевого слова. "
        f"Выбери из оставшихся слов два таких, которые ученик мог бы "
        f"ошибочно вставить вместо целевого, но так, чтобы они точно не подходили. "
        f"Верни ответ в формате JSON, где есть следующие ключи: "
        f"sentence (должно быть записано с пропуском ___), "
        f"translation (перевод предложения на русский), "
        f"words (список из правильного слова и двух неправильных, записанных в случайном порядке), "
        f"meanings (перевод каждого слова в том же порядке, что и в words), "
        f"answer (индекс правильного слова в списке words), "
        f"target_word (целевое слово, которое ты выбрал)."
    )

    try:
        response = json.loads(ask(prompt))
    except json.JSONDecodeError:
        logger.warning("choose_the_correct_word: LLM вернула не JSON")
        return None

    response["item_type"] = "word"
    response["item_key"] = response.get("target_word", word_keys[0])
    response["display"] = word_meanings.get(response["item_key"], "")

    return {"type": "choose_the_correct_word", "data": response}


def find_the_odd_word(words: list[dict], level: str, topic: str) -> dict | None:
    """Упражнение: найти лишнее слово."""
    if not words or len(words) < 4:
        return None

    word_keys = [w["item_key"] for w in words]
    word_meanings = {w["item_key"]: w["display"] for w in words}

    prompt = (
        f"Сделай упражнение по английскому для уровня {level}. "
        f"Тема урока: {topic}. "
        f"Из этих слов: {word_keys} (переводы: {word_meanings}) "
        f"выбери три таких, которые связаны с темой {topic}, "
        f"и одно, которое с ней НЕ связано. "
        f"Верни ответ в формате JSON, где есть следующие ключи: "
        f"words (список из 4 слов в случайном порядке), "
        f"translation (перевод каждого слова в том же порядке, что и в words), "
        f"answer (индекс лишнего слова), "
        f"explanation (почему это слово лишнее, на русском)."
    )

    try:
        response = json.loads(ask(prompt))
    except json.JSONDecodeError:
        logger.warning("find_the_odd_word: LLM вернула не JSON")
        return None

    # item_key — лишнее слово, его и надо отслеживать в goals
    try:
        odd_word = response["words"][response["answer"]]
    except (KeyError, IndexError):
        odd_word = ""

    response["item_type"] = "word"
    response["item_key"] = odd_word
    response["display"] = word_meanings.get(odd_word, "")

    return {"type": "find_the_odd_word", "data": response}


def make_pairs(words: list[dict], level: str, topic: str) -> dict | None:
    """Упражнение: сопоставить слова и их переводы.

    Возвращает список item_keys, потому что в этом упражнении
    пользователь работает сразу с несколькими словами.
    """
    if not words or len(words) < 4:
        return None

    word_pool = {w["item_key"]: w["display"] for w in words}

    prompt = (
        f"Сделай упражнение по английскому для уровня {level}. "
        f"Тема: {topic}. "
        f"Из этих слов и их переводов: {word_pool} "
        f"выбери 4-5 слов и составь упражнение на сопоставление. "
        f"Верни ответ в формате JSON, где есть следующие ключи: "
        f"words (список выбранных слов в случайном порядке), "
        f"translation (переводы в случайном порядке, не связанном с words), "
        f"answer (список индексов, где для каждой позиции из words указан "
        f"индекс правильного перевода из translation)."
    )

    try:
        response = json.loads(ask(prompt))
    except json.JSONDecodeError:
        logger.warning("make_pairs: LLM вернула не JSON")
        return None

    if len(response["words"]) != len(response["answer"]):
        logger.warning("make_pairs: длина words и answer не совпадает")
        return None

    response["item_type"] = "word"
    response["item_keys"] = response["words"]
    response["word_to_translation"] = {
        response["words"][i]: response["translation"][response["answer"][i]]
        for i in range(len(response["words"]))
    }

    return {"type": "make_pairs", "data": response}