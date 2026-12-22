"""Локальный пример. Откройте http://127.0.0.1:8000/lesson.html после запуска."""
from pathlib import Path
from secrets import token_urlsafe
from tempfile import SpooledTemporaryFile
from typing import Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from parts import course, data, games, speaking, vocabulary, voice

app = FastAPI(title="MultiLingo · учебный пример")
sessions = {}


async def current_user(request: Request, response: Response):
    """Временный номер в гостевом режиме."""
    token = request.cookies.get("multilingo_demo")
    if token not in sessions:
        token = token_urlsafe(24)
        sessions[token] = len(sessions) + 1
        response.set_cookie("multilingo_demo", token, httponly=True, samesite="strict")
    response.headers["Cache-Control"] = "no-store"
    return sessions[token]


# Режим выбирается один раз при запуске. Для гостевой версии база не нужна.
from accounts import configured_accounts

current_user, data = configured_accounts(app, current_user, data)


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
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    # goal сохраняет совместимость с ранее выпущенной формой и проверкой сайта.
    goal: Optional[Literal["travel", "study", "friends", "work"]] = None
    display_name: str = Field(default="Learner", min_length=1, max_length=80)
    native_language: str = Field(default="", max_length=60)
    english_level: str = Field(default="A1", min_length=1, max_length=10)
    study_frequency: str = Field(default="", max_length=120)
    interests: list[Literal["music", "film", "science", "games", "sport", "arts"]] = Field(
        default_factory=list, max_length=6
    )


@app.get("/api/me")
def profile(user_id: int = Depends(current_user)):
    return data.get_profile(user_id)


@app.put("/api/me")
def update_profile(profile: Profile, user_id: int = Depends(current_user)):
    data.save_profile(user_id, profile.model_dump(exclude_unset=True))
    return {"saved": True}


@app.get("/api/vocabulary")
def words(user_id: int = Depends(current_user)):
    return vocabulary.get_words(user_id)


def audio_response(text: str):
    try:
        return Response(
            voice.synthesize(text),
            media_type="audio/wav",
            headers={"Cache-Control": "private, no-store"},
        )
    except RuntimeError:
        raise HTTPException(503, "Озвучка недоступна. Проверь установку моделей.") from None


@app.get("/api/vocabulary/audio")
def pronounce(word: str, user_id: int = Depends(current_user)):
    # Озвучиваем только слова из словаря текущего ученика.
    groups = vocabulary.get_words(user_id)
    for group in ("learned", "upcoming"):
        for entry in groups[group]:
            if entry["word"] == word:
                return audio_response(entry["word"])
    raise HTTPException(404, "Слова нет в словаре.")


@app.get("/api/speaking")
def speech(user_id: int = Depends(current_user)):
    return speaking.get_prompt(user_id)


@app.get("/api/speaking/interviews")
def interviews(user_id: int = Depends(current_user)):
    return list(speaking.interviews().values())


@app.get("/api/speaking/interviews/{variant_id}/audio/{number}")
def interview_question(variant_id: int, number: int, user_id: int = Depends(current_user)):
    variant = speaking.interviews().get(variant_id)
    if not variant or not 1 <= number <= len(variant["questions"]):
        raise HTTPException(404, "Вопрос не найден.")
    return audio_response(speaking.for_voice(variant["questions"][number - 1]))


@app.get("/api/speaking/audio/{clip}")
def listen(clip: Literal["line", "example", "station"], user_id: int = Depends(current_user)):
    # Только готовые реплики задания. Текст и имена файлов от клиента не принимаем.
    text = "station" if clip == "station" else speaking.get_prompt(user_id)[clip]
    return audio_response(text)


@app.post("/api/speaking/transcribe")
async def recognize(request: Request, response: Response, user_id: int = Depends(current_user)):
    response.headers["Cache-Control"] = "no-store"
    mime = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if mime not in {"audio/webm", "audio/mp4", "audio/ogg", "audio/wav", "audio/x-wav"}:
        raise HTTPException(415, "Этот формат записи не поддерживается.")
    # После 1 МиБ буфер переходит на диск. При выходе из with запись удаляется.
    # PyAV выбирает чтение по первой букве режима, пока буфер в памяти.
    with SpooledTemporaryFile(mode="r+b", max_size=1024 * 1024) as recording:
        async for chunk in request.stream():
            if chunk:
                await run_in_threadpool(recording.write, chunk)
        if not recording.tell():
            raise HTTPException(422, "Запись пустая. Попробуй ещё раз.")
        recording.seek(0)
        try:
            text = await run_in_threadpool(voice.transcribe, recording)
        except ValueError:
            raise HTTPException(422, "Не удалось разобрать речь. Повтори ответ по-английски.") from None
        except RuntimeError:
            raise HTTPException(503, "Распознавание недоступно. Проверь установку моделей.") from None
    return {"text": text}


@app.get("/api/games/snake")
def snake(user_id: int = Depends(current_user), demo: bool = False):
    if demo:
        return games.snake_round([])
    try:
        dictionary = vocabulary.get_words(user_id)
    except (OSError, RuntimeError):
        raise HTTPException(503, "Словарь временно недоступен. Можно сыграть пробный раунд.") from None
    return games.snake_round(dictionary.get("cards", []))


@app.get("/api/games/round")
def game(user_id: int = Depends(current_user)):
    return games.get_round(user_id)


# Сначала все /api/... выше, затем только публичные файлы сайта.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="site")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
