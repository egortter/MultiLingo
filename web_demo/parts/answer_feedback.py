"""Проверка свободного ответа только по явному выбору ученика."""
from threading import BoundedSemaphore

from fastapi import HTTPException

from parts import lesson_generation
from parts.checking import Tester


# Проверки не должны занять все потоки сервера, пока модель отвечает.
_slots = BoundedSemaphore(2)


def evaluate(number, activity, prompt, answer):
    if len(answer) > 3000 or not _slots.acquire(blocking=False):
        return None
    try:
        result = Tester(ai_ask=lesson_generation.gateway).check_essay_or_speaking(
            number, activity, answer, prompt,
        )
    except (lesson_generation.Unavailable, ValueError, RuntimeError):
        return None
    finally:
        _slots.release()

    info = result["_meta"]
    tips = " ".join(" ".join(t.split())[:220] for t in info["errors"][:3])
    feedback = (f'AI score {result["score"]:g}/100 · Grammar {info["grammar_score"]:g} '
                f'· Meaning {info["meaning_score"]:g}. {tips}').strip()
    return result["score"], result["observations"][0]["is_correct"], feedback


def writing(number, task, answer):
    # Передаём условие с сервера. Образец ответа, профиль и история не нужны.
    prompt = task["question"] + "\n" + task.get("passage", "")
    result = evaluate(number, "writing", prompt, answer)
    if result is None:
        raise HTTPException(503, "AI feedback is unavailable. Try again or check just the word count.")
    _, correct, feedback = result
    return correct, feedback + (" Well done!" if correct else " Revise your answer and try again.")
