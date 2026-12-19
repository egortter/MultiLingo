"""Локальный пример. Откройте http://127.0.0.1:8000/lesson.html после запуска."""
from pathlib import Path
from secrets import token_urlsafe
from typing import Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from parts import course, data, games, speaking, vocabulary

app = FastAPI(title="MultiLingo · учебный пример")
sessions = {}


async def current_user(request: Request, response: Response):
    """Только для показа на своём компьютере. При подключении входа заменить эту функцию."""
    token = request.cookies.get("multilingo_demo")
    if token not in sessions:
        token = token_urlsafe(24)
        sessions[token] = len(sessions) + 1
        response.set_cookie("multilingo_demo", token, httponly=True, samesite="strict")
    response.headers["Cache-Control"] = "no-store"
    return sessions[token]


class Attempt(BaseModel):
    # Браузер присылает выбор. Ученика определяет API, правильность — модуль урока.
    model_config = ConfigDict(extra="forbid")
    exercise_id: int = Field(strict=True, gt=0)
    answer: str = Field(min_length=1, max_length=80)


@app.get("/api/lesson")
def lesson(user_id: int = Depends(current_user)):
    return course.get_lesson(user_id)


@app.post("/api/attempts")
def submit(attempt: Attempt, user_id: int = Depends(current_user)):
    try:
        result = course.check_answer(user_id, attempt.exercise_id, attempt.answer)
    except ValueError:
        raise HTTPException(422, "Задание или вариант не найден. Обнови страницу.") from None

    attempt_id = data.save_attempt(user_id, attempt.exercise_id, result["correct"])
    return {
        "attempt_id": attempt_id,
        "correct": result["correct"],
        "feedback": result["feedback"],
        "progress": data.get_progress(user_id),
    }


@app.get("/api/me/progress")
def progress(user_id: int = Depends(current_user)):
    return data.get_progress(user_id)


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goal: Optional[Literal["travel", "study", "friends", "work"]] = None
    occupation: Optional[Literal["school", "college", "work", "other"]] = None
    interests: list[Literal["music", "film", "science", "games", "sport", "arts"]] = Field(
        default_factory=list, max_length=6
    )
    hobbies: str = Field(default="", max_length=160)


@app.get("/api/me")
def profile(user_id: int = Depends(current_user)):
    return data.get_profile(user_id)


@app.put("/api/me")
def update_profile(profile: Profile, user_id: int = Depends(current_user)):
    data.save_profile(user_id, profile.model_dump())
    return {"saved": True}


@app.get("/api/vocabulary")
def words(user_id: int = Depends(current_user)):
    return vocabulary.get_words(user_id)


@app.get("/api/speaking")
def speech(user_id: int = Depends(current_user)):
    return speaking.get_prompt(user_id)


@app.get("/api/games/round")
def game(user_id: int = Depends(current_user)):
    return games.get_round(user_id)


# Сначала все /api/... выше, затем только публичные файлы сайта.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="site")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
