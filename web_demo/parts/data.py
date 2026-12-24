"""Память одного запуска. Впоследствии здесь можно подключить функции работы с БД."""
from itertools import count
from threading import Lock

from parts import avatars

profiles = {}
attempts = {}
listening_bests = {}
interview_questions = {}
numbers = count(1)
lock = Lock()


def get_profile(user_id):
    with lock:
        profile = profiles.get(user_id, {}).copy()
    choice = profile.pop("avatar", None)
    return {**profile, **avatars.visible(choice, profile.get("english_level"))}


def get_avatar(user_id, level):
    with lock:
        return avatars.visible(profiles.get(user_id, {}).get("avatar"), level)


def save_profile(user_id, profile):
    with lock:
        updated = {**profiles.get(user_id, {}), **profile}
        if "avatar" in profile:
            avatars.check_choice(profile["avatar"], updated.get("english_level"))
        profiles[user_id] = updated


def save_attempt(user_id, exercise_id, is_correct, duration_seconds=0):
    with lock:
        attempt_id = next(numbers)
        attempts.setdefault(user_id, []).append((attempt_id, exercise_id, is_correct))
    return attempt_id


def save_activity(user_id, activity_type, duration_seconds, score=None, max_score=None):
    # В гостевом примере нет отчёта Progress. Не смешиваем другие занятия
    # с отметками о прохождении фиксированного курса.
    return None


def record_listening(user_id, key, score, total):
    with lock:
        results = listening_bests.setdefault(user_id, {})
        if key not in results or score > results[key]["score"]:
            results[key] = {"score": score, "total": total}


def record_interview_question(user_id, variant_id, number):
    with lock:
        interview_questions.setdefault(user_id, {}).setdefault(str(variant_id), set()).add(number)


def get_practice_history(user_id):
    with lock:
        return {
            "listening": listening_bests.get(user_id, {}).copy(),
            "speaking": {key: sorted(ids) for key, ids in interview_questions.get(user_id, {}).items()},
        }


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
