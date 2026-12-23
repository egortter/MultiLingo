"""Фиксированный курс. Задания и разборы пока не требуют генератора."""
import re
from string import ascii_lowercase

from . import checking
from .exercises import EXERCISES

# Прежний учебный пример оставляем для /api/lesson и его сохранённых попыток.

TASK = {
    "exercise_id": 1,
    "title": "A day in London",
    "topic": "Lesson 1 · Travel",
    "description": "Learn to ask for directions and understand the answers.",
    "question": "How would you ask for directions to the station?",
    "choices": [
        {"id": "a", "text": "How much is a train ticket?"},
        {"id": "b", "text": "Excuse me, how do I get to the station?"},
        {"id": "c", "text": "What time does the train leave?"},
    ],
}

# Правильный ответ и разбор остаются в Python.
FEEDBACK = {
    "a": "That question asks about the ticket price. Try again.",
    "b": "Correct! Use “How do I get to…?” to ask for directions.",
    "c": "That question asks about the departure time. Try again.",
}


def get_lesson(user_id):
    return TASK


# Display strings for the course. Keep exercise IDs, answer keys and section values unchanged.
SECTIONS = {"Слова": "Vocabulary", "Грамматика": "Grammar", "Чтение": "Reading", "Письмо": "Writing"}
ENGLISH = {
    101: ("Fill in the gap", "Which word fits the gap?",
          "An adventure is an exciting experience. An address tells you where someone lives."),
    102: ("Odd one out", "Which word doesn’t belong to the topic of travel?",
          "A kitchen is a room for cooking. The other words are all about trips."),
    103: ("Word matching", "Match each word to its translation. Use each translation once.",
          "Holiday — отпуск, bookstore — книжный магазин, family — семья, hotel — гостиница, souvenir — сувенир."),
    104: ("Translate a word", "What’s the English word for «бизнес, дело»? It has eight letters and starts with b.",
          "Business — бизнес, дело. To start a business — открыть своё дело."),
    105: ("Correct the sentence", "Fix the mistake in the past continuous. Write the whole sentence.",
          "In the past continuous, use we were followed by the -ing form of the verb."),
    106: ("Actions in progress", "How do you say «Она сейчас фотографирует мост» in the present continuous?",
          "The action is happening now. Use she is followed by taking."),
    107: ("First conditional", "Use the correct forms of rain and stay in the first conditional. Write the whole sentence.",
          "Use the present simple after if (rains) and will stay for the result."),
    108: ("Choose a title", "Read the passage and choose the best title.",
          "The phrase “as we watched the film” tells you the musicians played during the screening."),
    109: ("True statements", "Read the passage and select all the true statements.",
          "Maya studied engineering and taught maths. The driver suggested changing the route, "
          "and the students cut the journey by fifteen minutes."),
    110: ("Translate a sentence", "Translate «Наш пункт назначения — Лондон». Start with Our and use destination.",
          "Our destination is London. Use is between the subject and the name of the city."),
    111: ("My hobby", "Answer the question in English. Write 20 to 40 words.",
          "Compare your answer with this example. “My favourite hobby is taking photos of birds. "
          "I started last summer when my grandfather gave me his old camera and took me to the park.”"),
}


def vocabulary_hidden(task, hidden):
    if not hidden or task["section"] != "Слова":
        return False
    # В парах английские слова находятся в words, для ввода — в ключе ответа.
    terms = task.get("words") or task.get("choices") or task["solution"]
    return any(normalize(word) in hidden for word in terms)


def get_course(solved, hidden=()):
    """Отдаём только поля для показа. Каждый ученик получает свои отметки."""
    exercises = []
    fields = ("section", "title", "kind", "question", "passage", "words", "min_words", "max_words")
    for number, task in EXERCISES.items():
        if vocabulary_hidden(task, hidden):
            continue
        item = {key: task[key] for key in fields if key in task}
        if number in ENGLISH:
            item["title"], item["question"], _ = ENGLISH[number]
        item["section_label"] = SECTIONS.get(task["section"], task["section"])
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


def check_answer(user_id, exercise_id, answer, hidden=(), *, ai_check=False):
    if ai_check and EXERCISES.get(exercise_id, {}).get("kind") != "writing":
        raise ValueError("AI feedback is only available for short writing.")
    if exercise_id == TASK["exercise_id"] and isinstance(answer, str) and answer in FEEDBACK:
        return {"correct": checking.exact(exercise_id, "vocabulary", answer, "b"), "feedback": FEEDBACK[answer]}
    task = EXERCISES.get(exercise_id)
    if not task or vocabulary_hidden(task, hidden):
        raise ValueError("Задание или вариант не найден. Обнови страницу.")

    explanation = ENGLISH[exercise_id][2] if exercise_id in ENGLISH else task["explanation"]
    activity = SECTIONS[task["section"]].lower()
    if task["kind"] in ("text", "writing"):
        if not isinstance(answer, str) or not normalize(answer):
            raise ValueError("Введи ответ.")
        if task["kind"] == "writing":
            # Тот же подсчёт в lesson.js. Сокращения и слова с дефисом считаем за одно.
            count = len(re.findall(r"[a-zA-Z]+(?:['’-][a-zA-Z]+)*", answer))
            enough = task["min_words"] <= count <= task["max_words"]
            if enough and ai_check:
                from parts.answer_feedback import writing
                correct, feedback = writing(exercise_id, task, answer)
                return {"correct": correct, "feedback": feedback}
            detail = explanation if enough else (
                f"Write between {task['min_words']} and {task['max_words']} words."
            )
            return {"correct": enough, "feedback": f"Word count · {count}. {detail}"}
        correct = any(checking.exact(exercise_id, activity, answer, expected, normalizer=normalize)
                      for expected in task["solution"])
    else:
        correct = check_choices(exercise_id, activity, task, answer)

    message = "Correct! " if correct else "Try again. "
    return {"correct": correct, "feedback": message + explanation}
