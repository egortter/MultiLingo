"""Проверка свободного ответа только по явному выбору ученика."""
import asyncio
from secrets import token_urlsafe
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
    tips = [" ".join(t.split())[:220] for t in info["errors"] if t.strip()]
    feedback = (f'AI score {result["score"]:g}/100 · Grammar {info["grammar_score"]:g} '
                f'· Meaning {info["meaning_score"]:g}.')
    feedback += "".join(f"\n• {tip}" for tip in tips[:3])
    return result["score"], result["observations"][0]["is_correct"], feedback


def writing(number, task, answer):
    # Передаём условие с сервера. Образец ответа, профиль и история не нужны.
    prompt = task["question"] + "\n" + task.get("passage", "")
    result = evaluate(number, "writing", prompt, answer)
    if result is None:
        raise HTTPException(503, "AI feedback is unavailable. Try again or check just the word count.")
    _, correct, feedback = result
    status = "Passed." if correct else "Revise your answer and try again."
    return correct, f"{feedback}\n{status}"


# На сайте один процесс. Ожидание модели не должно занимать очередь распознавания
# голоса, общую для интервью и диктовки. Браузер забирает только итог своей проверки.
_interviews = {}


def start_interview(user_id, number, question, text, seconds, save):
    def grade():
        review = evaluate(number, "speaking", question, text)
        if review is None:
            save(user_id, "speaking", seconds)
            return "AI feedback is unavailable. This answer has no score."
        score, _, feedback = review
        save(user_id, "speaking", seconds, score, 100)
        return feedback

    loop = asyncio.get_running_loop()
    ticket = token_urlsafe(24)
    key = user_id, ticket
    task = loop.create_task(asyncio.to_thread(grade))
    _interviews[key] = task

    def finished(done):
        # Ученик мог уйти со страницы. Не держим расшифровку и исключения.
        if done.cancelled() or done.exception() is not None:
            _interviews.pop(key, None)
        else:
            loop.call_later(120, _interviews.pop, key, None)

    task.add_done_callback(finished)
    return ticket


async def interview_result(user_id, ticket):
    task = _interviews.get((user_id, ticket))
    if task is None:
        raise HTTPException(404, "Feedback is no longer available.")
    # Повторный запрос читает тот же результат. Отмена запроса не отменяет запись.
    return await asyncio.shield(task)
