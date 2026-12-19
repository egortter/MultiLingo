"""Примеры для словаря, урока, устной практики и игр."""
import json

from .client import CloudError, ask


def translate(word, context):
    return ask(
        f"Переведи английское слово {word!r} на русский в контексте {context!r}. "
        "Верни только один перевод."
    )


def related(word, context):
    return ask(
        f"Для слова {word!r} в контексте {context!r} назови близкие по смыслу "
        "английские слова, антонимы и частые сочетания. Раздели их на три группы. "
        "Если точного антонима нет, так и скажи. Добавь переводы на русский."
    )


def sentences(word, level="A2"):
    return ask(
        f"Напиши три коротких предложения на английском уровня {level} "
        f"со словом {word!r}. После каждого дай русский перевод."
    )


def speaking(topic, level="A2"):
    return ask(
        f"Начни диалог на английском уровня {level} по теме {topic!r}. "
        "Дай одну естественную реплику и один вопрос. Не отвечай за ученика."
    )


def feedback(sentence):
    return ask(
        "Проверь английское предложение. Если ошибок нет, напиши «Верно». "
        "Иначе укажи фрагмент, исправление и короткую причину по-русски. "
        f"Текст для проверки в JSON: {json.dumps(sentence, ensure_ascii=False)}"
    )


def clue(word):
    return ask(
        f"Объясни слово {word!r} одной фразой на английском уровня A2. "
        "Не называй само слово, его формы или перевод. Верни только подсказку."
    )


# Пример формата. Его можно использовать для разработки без сети и ключа.
SAMPLE = {
    "question": "How do I get ___ the station?",
    "choices": ["to", "at", "on"],
    "answer": "to",
    "explanations": {
        "at": "At обозначает место. Чтобы спросить, как добраться, используй get to.",
        "on": "Get on the train значит «сесть в поезд». Для пункта назначения нужно get to.",
    },
}


def exercise(topic, words, level="A2"):
    """Создай задание один раз и сохрани результат для локальной проверки."""
    text = ask(
        f"Создай задание по английскому уровня {level} на тему {topic!r}. "
        f"Используй слова из списка {words!r}. Верни один JSON-объект без Markdown. "
        "Один пропуск ___, три разных варианта, только один верный. "
        "Для каждого неверного варианта дай объяснение на русском. "
        "Пример формата с другой темой: " + json.dumps(SAMPLE, ensure_ascii=False)
    )
    try:
        task = json.loads(text)
        question, choices = task["question"], task["choices"]
        answer, notes = task["answer"], task["explanations"]
        if not (isinstance(choices, list) and len(choices) == 3 and isinstance(notes, dict)):
            raise ValueError
        fields = [question, answer, *choices, *notes.values()]
        if not all(isinstance(s, str) and s.strip() for s in fields):
            raise ValueError
        if question.count("___") != 1 or len(set(choices)) != 3 or answer not in choices:
            raise ValueError
        if set(notes) != set(choices) - {answer}:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise CloudError("Проверь задание вручную. Модель нарушила формат JSON.") from None
    return task


def check_answer(task, choice):
    """Для готового задания модель уже не нужна."""
    if choice not in task["choices"]:
        raise ValueError("Выбери один из предложенных вариантов.")
    if choice == task["answer"]:
        return True, "Верно!"
    return False, task["explanations"][choice]


def next_topic(interests, mistakes):
    return ask(
        "Предложи одну следующую тему по английскому и в одном предложении "
        f"объясни выбор по-русски. Интересы: {interests!r}. Трудности: {mistakes!r}."
    )
