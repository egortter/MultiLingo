"""Память одного запуска. Впоследствии здесь можно подключить функции работы с БД."""
from itertools import count
from threading import Lock

profiles = {}
attempts = {}
numbers = count(1)
lock = Lock()


def get_profile(user_id):
    return profiles.get(user_id, {})


def save_profile(user_id, profile):
    profiles[user_id] = profile


def save_attempt(user_id, exercise_id, is_correct, duration_seconds=0):
    with lock:
        attempt_id = next(numbers)
        attempts.setdefault(user_id, []).append((attempt_id, exercise_id, is_correct))
    return attempt_id


def save_activity(user_id, activity_type, duration_seconds, score=None, max_score=None):
    # В гостевом примере нет отчёта Progress. Не смешиваем другие занятия
    # с отметками о прохождении фиксированного курса.
    return None


def solved_exercises(user_id):
    with lock:
        return {number for _, number, correct in attempts.get(user_id, []) if correct}


def get_progress(user_id):
    with lock:
        rows = list(attempts.get(user_id, []))
    solved = {exercise_id for _, exercise_id, correct in rows if correct}
    return {
        "attempts": len(rows),
        "correct": sum(correct for _, _, correct in rows),
        "solved": len(solved),
    }
