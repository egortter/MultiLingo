"""Tester проверяет ответы. Функция из vocabulary/main.py определяет и сохраняет уровень."""
from contextlib import closing
from hashlib import sha256
import json
import sqlite3
from typing import Literal

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from parts import checking
from parts.placement_feedback import EXPLANATIONS
from parts.placement_source import bind, get_test_api

TEST = get_test_api()
IDS = {q["id"] for q in TEST}
REVISION = sha256(json.dumps(TEST, sort_keys=True).encode()).hexdigest()


class Choice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: int = Field(strict=True, gt=0)
    # null — явный выбор I don't know. Пропущенные вопросы не принимаем.
    answer: Literal["A", "B", "C"] | None


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = Field(max_length=128)
    answers: list[Choice] = Field(min_length=len(TEST), max_length=len(TEST))


def _check_answers(answers):
    # Функция Аяза принимает ключи вариантов. Передаём ключ только за верный
    # ответ, для ошибки и «не знаю» оставляем вопрос в знаменателе с None.
    selected = {a.id: a.answer for a in answers}
    checked = []
    mistakes = []
    for q in TEST:
        number, expected = q["id"], q["correct"]
        choice = selected[number]
        correct = checking.exact(number, "grammar", choice or "", expected)
        checked.append({"id": number, "answer": expected if correct else None})
        if not correct:
            # Варианты на странице перемешаны. Показываем слова, а не ключи A/B/C.
            mistakes.append({
                "id": number, "level": q["level"], "question": q["question"],
                "selected": q["options"].get(choice), "correct": q["options"][expected],
                "explanation": EXPLANATIONS[q["question"]],
            })
    return checked, mistakes


def install(app, current_user, data, cookie):
    def version(request, user_id):
        # Черновик из старой вкладки нельзя записать после смены сеанса или вопросов.
        token = request.cookies.get(cookie, "")
        return sha256(f"{REVISION}:{user_id}:{token}".encode()).hexdigest()

    @app.get("/api/me/placement")
    def begin(request: Request, user_id: int = Depends(current_user)):
        return {
            "version": version(request, user_id),
            "questions": [{key: q[key] for key in ("id", "question", "options")} for q in TEST],
        }

    @app.post("/api/me/placement")
    def finish(payload: Submission, request: Request, user_id: int = Depends(current_user)):
        if payload.version != version(request, user_id):
            raise HTTPException(409, "Your session or test has changed. Start a new test.")
        if {a.id for a in payload.answers} != IDS:
            raise HTTPException(422, "Each question needs exactly one answer.")
        answers, mistakes = _check_answers(payload.answers)
        if hasattr(data, "backend"):
            update_level_after_test = bind(data.backend.get_connection)
            level, by_level = update_level_after_test(user_id, answers)
        else:
            # В автономном примере профили живут в памяти, общей БД там нет.
            with closing(sqlite3.connect(":memory:")) as db:
                db.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, english_level, updated_at)")
                db.execute("INSERT INTO users (id) VALUES (?)", (user_id,))
                level, by_level = bind(lambda: db)(user_id, answers)
            data.save_profile(user_id, {"english_level": level})
        return {"level": level, "by_level": by_level, "mistakes": mistakes, **data.get_avatar(user_id, level)}
