"""Проверка рассказа и расшифровки интервью через Tester."""
import asyncio
import re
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


def writing(number, task, answer, *, ai_check):
    # В прежней форме отсутствие флага означало «проверить только длину».
    # Не отправляем такой текст модели и не записываем попытку.
    if not ai_check:
        raise HTTPException(409, "Writing checks have changed. Copy your text, reload the page and submit again.")
    count = len(re.findall(r"[a-zA-Z]+(?:['’-][a-zA-Z]+)*", answer))
    low, high = task["min_words"], task["max_words"]
    if not low <= count <= high:
        raise HTTPException(422, f"Word count · {count}. Write {low}–{high} words in English.")
    # Передаём условие с сервера. Образец ответа, профиль и история не нужны.
    prompt = task["question"] + "\n" + task.get("passage", "")
    result = evaluate(number, "writing", prompt, answer)
    if result is None:
        raise HTTPException(503, "GigaChat is unavailable. Your answer is still here. Try again shortly.")
    _, correct, feedback = result
    status = "Passed." if correct else "Revise your answer and try again."
    return correct, f"Word count · {count}. {feedback}\n{status}"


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
