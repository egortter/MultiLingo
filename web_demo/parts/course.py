"""Временные данные урока. Здесь будут вызовы модуля курса."""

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


def check_answer(user_id, exercise_id, answer):
    if get_lesson(user_id)["exercise_id"] != exercise_id or answer not in FEEDBACK:
        raise ValueError("Unknown task or answer")
    return {"correct": answer == "b", "feedback": FEEDBACK[answer]}
