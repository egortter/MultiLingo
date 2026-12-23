"""Фиксированный курс. Задания и разборы пока не требуют генератора."""
import re
from string import ascii_lowercase

from . import checking
from .exercises import EXERCISES

# Прежний учебный пример оставляем для /api/lesson и его сохранённых попыток.

TASK = {
    "exercise_id": 1,
    "title": "A day in London",
    "topic": "Урок 1 · Путешествия",
    "description": "Учимся спрашивать дорогу и понимать ответы.",
    "question": "Как спросить дорогу до вокзала?",
    "choices": [
        {"id": "a", "text": "How much is a train ticket?"},
        {"id": "b", "text": "Excuse me, how do I get to the station?"},
        {"id": "c", "text": "What time does the train leave?"},
    ],
}

# Правильный ответ и разбор остаются в Python.
FEEDBACK = {
    "a": "Это вопрос о цене билета. Попробуй ещё раз.",
    "b": "Верно! «How do I get to…?» значит «Как добраться до…?»",
    "c": "Это вопрос о времени отправления. Попробуй ещё раз.",
}


def get_lesson(user_id):
    return TASK


SECTIONS = {"Слова": "Vocabulary", "Грамматика": "Grammar", "Чтение": "Reading", "Письмо": "Writing"}


def get_course(solved):
    """Отдаём только поля для показа. Каждый ученик получает свои отметки."""
    exercises = []
    fields = ("section", "title", "kind", "question", "passage", "words", "min_words", "max_words")
    for number, task in EXERCISES.items():
        item = {key: task[key] for key in fields if key in task}
        if "choices" in task:
            item["choices"] = [{"id": key, "text": text}
                               for key, text in zip(ascii_lowercase, task["choices"])]
        exercises.append(dict(item, exercise_id=number, solved=number in solved))
    return exercises


def normalize(text):
    text = text.casefold().replace("’", "'").replace(",", " ")
    return " ".join(text.strip().rstrip(".!?").split())


def check_choices(number, activity, task, answer):
    keys = set(ascii_lowercase[:len(task["choices"])])
    if task["kind"] == "single":
        if not isinstance(answer, str) or answer not in keys:
            raise ValueError("Выбери один из вариантов.")
        return checking.exact(number, activity, answer, task["solution"])

    if not isinstance(answer, list) or not answer or not set(answer) <= keys:
        raise ValueError("Проверь выбранные варианты.")
    if len(set(answer)) != len(answer):
        raise ValueError("Используй каждый вариант только один раз.")
    if task["kind"] == "pairs":
        if len(answer) != len(task["words"]):
            raise ValueError("Для каждого слова нужен перевод.")
        return checking.pairs(number, answer, task["solution"])[0]
    return checking.choices(number, activity, answer, task["solution"])


def check_answer(user_id, exercise_id, answer):
    if exercise_id == TASK["exercise_id"] and isinstance(answer, str) and answer in FEEDBACK:
        return {"correct": checking.exact(exercise_id, "vocabulary", answer, "b"), "feedback": FEEDBACK[answer]}
    task = EXERCISES.get(exercise_id)
    if not task:
        raise ValueError("Задание или вариант не найден. Обнови страницу.")

    activity = SECTIONS[task["section"]].lower()
    if task["kind"] in ("text", "writing"):
        if not isinstance(answer, str) or not normalize(answer):
            raise ValueError("Введи ответ.")
        if task["kind"] == "writing":
            # Тот же подсчёт в lesson.js. Сокращения и слова с дефисом считаем за одно.
            count = len(re.findall(r"[a-zA-Z]+(?:['’-][a-zA-Z]+)*", answer))
            enough = task["min_words"] <= count <= task["max_words"]
            detail = task["explanation"] if enough else (
                f"Нужно от {task['min_words']} до {task['max_words']} слов."
            )
            return {"correct": enough, "feedback": f"Слов в ответе — {count}. {detail}"}
        correct = any(checking.exact(exercise_id, activity, answer, expected, normalizer=normalize)
                      for expected in task["solution"])
    else:
        correct = check_choices(exercise_id, activity, task, answer)

    message = "Верно! " if correct else "Попробуй ещё раз. "
    return {"correct": correct, "feedback": message + task["explanation"]}
