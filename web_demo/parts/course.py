"""Временные данные урока. Здесь будут вызовы модуля курса."""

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


def check_answer(user_id, exercise_id, answer):
    if get_lesson(user_id)["exercise_id"] != exercise_id or answer not in FEEDBACK:
        raise ValueError("Неизвестное задание или ответ")
    return {"correct": answer == "b", "feedback": FEEDBACK[answer]}
