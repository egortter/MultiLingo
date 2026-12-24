"""Локальный пример. Откройте http://127.0.0.1:8000/lesson.html после запуска."""
from pathlib import Path
from secrets import token_urlsafe
from tempfile import SpooledTemporaryFile
from typing import Literal, Optional

from fastapi import Query, Depends, FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from parts import course, data, games, snake_check, speaking, vocabulary, voice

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
    answer: str | list[str] = Field(min_length=1, max_length=1000)


@app.get("/api/course")
def exercises(user_id: int = Depends(current_user)):
    return course.get_course(data.solved_exercises(user_id))


@app.get("/api/lesson")
def lesson(user_id: int = Depends(current_user)):
    return course.get_lesson(user_id)


@app.post("/api/attempts")
def submit(attempt: Attempt, user_id: int = Depends(current_user)):
    try:
        result = course.check_answer(user_id, attempt.exercise_id, attempt.answer)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None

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


from parts import game_progress

game_progress.install(app, current_user, data, vocabulary)


class SnakeCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    endless: bool = Field(default=False, strict=True)
    round_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{32}$")
    # За 30 минут при 320 мс на шаг получится не больше 5625 шагов.
    moves: str = Field(min_length=1, max_length=6000, pattern=r"^[udlr]+$")


def snake_words(user_id, demo, *, continuing=False):
    try:
        cards = [] if demo else vocabulary.get_words(user_id).get("cards", [])
        return games.snake_round(cards, continuing=continuing, hidden=vocabulary.hidden_words(user_id))
    except games.InsufficientWords:
        raise HTTPException(409, "Add five short words to your dictionary to play.") from None
    except (OSError, RuntimeError):
        raise HTTPException(503, "Словарь временно недоступен. Можно сыграть пробный раунд.") from None


@app.get("/api/games/snake")
def snake(response: Response, user_id: int = Depends(current_user), demo: bool = False):
    response.headers["Cache-Control"] = "no-store"
    return snake_check.issue(user_id, snake_words(user_id, demo))


@app.post("/api/games/snake/check")
def check_snake(attempt: SnakeCheck, user_id: int = Depends(current_user)):
    def following(demo):
        return snake_words(user_id, demo, continuing=True)

    try:
        result = snake_check.check(user_id, attempt.round_id, attempt.moves,
                                   following if attempt.endless else None,
                                   save_activity=data.save_activity)
    except ValueError:
        raise HTTPException(422, "Invalid sequence of moves.") from None
    if result is None:
        raise HTTPException(410, "Start a new round.")
    return result


@app.get("/api/games/wordblast")
def wordblast(response: Response, level: int = Query(1, ge=1, le=3),
              user_id: int = Depends(current_user)):
    response.headers["Cache-Control"] = "no-store"
    try:
        cards = vocabulary.get_words(user_id)["cards"]
        return games.issue_wordblast(user_id, cards, level, hidden=vocabulary.hidden_words(user_id))
    except games.InsufficientWords:
        raise HTTPException(409, "Choose another level or add more words to your dictionary.") from None
    except vocabulary.Unavailable:
        raise
    except (OSError, RuntimeError):
        raise HTTPException(503, "Could not load a round. Try again.") from None


class WordBlastCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    round_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{32}$")
    letters: str = Field(pattern=r"^[a-z]{5}$")
    first_letters: str | None = Field(default=None, pattern=r"^[a-z]{5}$")
    duration_seconds: int = Field(strict=True, ge=0, le=3600)


@app.post("/api/games/wordblast/check")
def check_wordblast(attempt: WordBlastCheck, user_id: int = Depends(current_user)):
    try:
        saved = games.finish_wordblast(user_id, attempt.round_id, attempt.letters,
                                       attempt.duration_seconds, data.save_activity,
                                       first_letters=attempt.first_letters)
    except ValueError:
        raise HTTPException(422, "Check the missing letters.") from None
    if not saved:
        raise HTTPException(410, "Start a new round.")
    return {"saved": True}


@app.get("/api/games/crossword")
def crossword(response: Response, user_id: int = Depends(current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    cards = vocabulary.get_words(user_id)["cards"]
    try:
        payload = games.crossword_round(cards, hidden=vocabulary.hidden_words(user_id))
        return game_progress.crossword_round(user_id, payload)
    except games.InsufficientWords:
        raise HTTPException(409, "Save more words with definitions and translations to build a crossword.") from None


@app.get("/api/games/round")
def game(user_id: int = Depends(current_user)):
    return games.get_round(user_id)


# Сначала все /api/... выше, затем только публичные файлы сайта.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="site")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
