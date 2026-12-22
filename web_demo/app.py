"""Локальный пример. Откройте http://127.0.0.1:8000/lesson.html после запуска."""
from pathlib import Path
import re
from threading import BoundedSemaphore
from secrets import token_urlsafe
from tempfile import SpooledTemporaryFile
from typing import Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, field_validator

from parts import course, data, games, speaking, vocabulary, voice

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


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(strict=True, min_length=1, max_length=240)

    @field_validator("text")
    @classmethod
    def english(cls, value):
        text = " ".join(value.split()).translate(str.maketrans("’‘‐‑", "''--"))
        if not re.search("[A-Za-z]", text) or not re.fullmatch(r"""[a-zA-Z0-9 ,.!?;:'"()&…–—-]+""", text):
            raise ValueError("Выдели английский текст.")
        return text


@app.exception_handler(vocabulary.Unavailable)
async def vocabulary_error(request, error):
    busy = isinstance(error, vocabulary.Busy)
    message = ("Словарь занят. Подожди несколько секунд и попробуй ещё раз." if busy
               else "Словарь временно недоступен. Попробуй ещё раз.")
    return JSONResponse({"detail": message}, status_code=429 if busy else 503,
                        headers={"Cache-Control": "no-store"})


@app.get("/api/vocabulary")
def words(user_id: int = Depends(current_user)):
    return vocabulary.get_words(user_id)


@app.post("/api/vocabulary")
def add_to_vocabulary(selection: Selection, user_id: int = Depends(current_user)):
    word = selection.text.strip(" .,!?;:'\"()…")
    if len(word) > 64 or not re.fullmatch("[a-zA-Z]+(?:['-][a-zA-Z]+)*", word):
        raise HTTPException(422, "В словарь можно добавить только одно слово.")
    return vocabulary.add_word(word.lower(), user_id)


@app.post("/api/selection/translate")
def translate_selection(selection: Selection, user_id: int = Depends(current_user)):
    return vocabulary.translate(selection.text, user_id)


_audio_slots = BoundedSemaphore(2)


@app.post("/api/selection/audio")
def pronounce_selection(selection: Selection, user_id: int = Depends(current_user)):
    if not _audio_slots.acquire(blocking=False):
        raise HTTPException(429, "Озвучка занята. Попробуй чуть позже.")
    try:
        # Используем ту же модель Андрея, что для реплик аудирования.
        return audio_response(selection.text)
    finally:
        _audio_slots.release()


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
    for card in vocabulary.get_words(user_id)["cards"]:
        if card["word"] == word:
            return audio_response(word)
    raise HTTPException(404, "Слова нет в словаре.")


@app.get("/api/speaking")
def speech(user_id: int = Depends(current_user)):
    return speaking.get_prompt(user_id)


@app.get("/api/speaking/audio/{clip}")
def listen(clip: Literal["line", "example", "station"], user_id: int = Depends(current_user)):
    # Только готовые реплики задания. Текст и имена файлов от клиента не принимаем.
    text = "station" if clip == "station" else speaking.get_prompt(user_id)[clip]
    return audio_response(text)


@app.post("/api/speaking/transcribe")
async def recognize(request: Request, response: Response):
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


@app.get("/api/games/round")
def game(user_id: int = Depends(current_user)):
    return games.get_round(user_id)


# Сначала все /api/... выше, затем только публичные файлы сайта.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="site")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
