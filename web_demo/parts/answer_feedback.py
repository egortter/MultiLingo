"""Проверка перевода, рассказа и интервью, разбор ошибок в грамматике через Tester."""
import asyncio
import re
from secrets import token_urlsafe
from threading import BoundedSemaphore

from anyio import from_thread
from fastapi import HTTPException

from parts import lesson_generation
from parts.checking import Tester


# Проверки не должны занять все потоки сервера, пока модель отвечает.
_slots = BoundedSemaphore(2)

# Разборы не должны занимать два места для обязательных проверок.
_grammar_slot = BoundedSemaphore(1)
_grammar = {}


def _issue(user_id, context):
    # Обе операции со словарём выполняются в цикле событий приложения.
    # Храним текст только до первого запроса разбора или до истечения минуты.
    if len(_grammar) >= 512:
        return {}
    ticket = token_urlsafe(24)
    key = user_id, ticket
    _grammar[key] = context
    asyncio.get_running_loop().call_later(60, _grammar.pop, key, None)
    return {"explanation_ticket": ticket}


def grammar_review(user_id, task, answer, correct):
    """Вызывается из синхронного обработчика после сохранения попытки."""
    if correct or not task or task["kind"] != "text":
        return {}
    if task.get("activity_type") != "grammar" and task.get("section") != "Грамматика":
        return {}
    solution = task["solution"]
    solutions = [solution] if isinstance(solution, str) else solution
    context = (task["question"], task.get("passage", ""), answer, solutions)
    return from_thread.run_sync(_issue, user_id, context)


def _explain(context):
    if not _grammar_slot.acquire(blocking=False):
        return None
    try:
        return Tester(ai_ask=lesson_generation.gateway).explain_grammar(*context)
    except (lesson_generation.Unavailable, ValueError, RuntimeError):
        return None
    finally:
        _grammar_slot.release()


async def grammar_result(user_id, ticket):
    context = _grammar.pop((user_id, ticket), None)
    if context is None:
        raise HTTPException(404, "Feedback is no longer available.")
    return await asyncio.to_thread(_explain, context)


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
    feedback = (f'Score {result["score"]:g}/100 · Grammar {info["grammar_score"]:g} '
                f'· Meaning {info["meaning_score"]:g}.')
    feedback += "".join(f"\n• {tip}" for tip in tips[:3])
    return result["score"], result["observations"][0]["is_correct"], feedback


def translation(source, example, answer, *, ai_check):
    """Вызываем только при расхождении с образцом, до записи попытки."""
    if not ai_check:
        raise HTTPException(409, "Translation checks have changed. Copy your answer, reload the page and try again.")
    if not re.search("[a-zA-Z]", answer):
        raise HTTPException(422, "Write your translation in English.")

    unavailable = "We couldn’t check your translation. Your answer is still here. Try again shortly."
    if not _slots.acquire(blocking=False):
        raise HTTPException(503, unavailable)
    try:
        result = Tester(ai_ask=lesson_generation.gateway).check_translation(source, example, answer)
    except (lesson_generation.Unavailable, ValueError, RuntimeError):
        raise HTTPException(503, unavailable) from None
    finally:
        _slots.release()

    if result["verdict"] == "unsure":
        raise HTTPException(503, "We couldn’t tell if the meaning matches. Try again or rephrase your answer.")
    if result["verdict"] == "accept":
        return True, "Correct!"
    return False, "Try again. " + result["hint"]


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
        raise HTTPException(503, "We couldn’t check your answer. Your text is still here. Try again shortly.")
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
            return "Feedback is unavailable. This answer has no score."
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
