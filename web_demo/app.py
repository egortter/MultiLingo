"""Локальный пример. Откройте http://127.0.0.1:8000/lesson.html после запуска."""
from hashlib import sha256
from pathlib import Path
import re
from threading import BoundedSemaphore
from secrets import token_urlsafe
from tempfile import SpooledTemporaryFile
from typing import Literal, Optional

from fastapi import Query, Depends, FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, field_validator

from parts import course, data, games, listening, snake_check, speaking, vocabulary, voice

app = FastAPI(title="MultiLingo · учебный пример")
app.include_router(listening.router)
sessions = {}


async def current_user(request: Request, response: Response):
    """Временный номер в гостевом режиме."""
    token = request.cookies.get("multilingo_demo")
    if token not in sessions:
        token = token_urlsafe(24)
        sessions[token] = len(sessions) + 1
        response.set_cookie("multilingo_demo", token, httponly=True, samesite="strict")
    request.state.demo_token = token
    response.headers["Cache-Control"] = "no-store"
    return sessions[token]


# Режим выбирается один раз при запуске. Для гостевой версии база не нужна.
from accounts import COOKIE, configured_accounts
from parts import answer_feedback, placement

current_user, data = configured_accounts(app, current_user, data)
placement.install(app, current_user, data, COOKIE)


class Attempt(BaseModel):
    # Браузер присылает выбор. Ученика определяет API, правильность — модуль урока.
    model_config = ConfigDict(extra="forbid")
    exercise_id: int = Field(strict=True, gt=0)
    duration_seconds: int = Field(default=0, strict=True, ge=0, le=3600)
    answer: str | list[str] = Field(min_length=1, max_length=1000)
    ai_check: bool = Field(default=False, strict=True)


@app.get("/api/course")
def exercises(user_id: int = Depends(current_user)):
    return course.get_course(data.solved_exercises(user_id), vocabulary.hidden_words(user_id))


@app.get("/api/lesson")
def lesson(user_id: int = Depends(current_user)):
    return course.get_lesson(user_id)


@app.post("/api/attempts")
def submit(attempt: Attempt, user_id: int = Depends(current_user)):
    try:
        result = course.check_answer(user_id, attempt.exercise_id, attempt.answer,
                                     vocabulary.hidden_words(user_id), ai_check=attempt.ai_check)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None

    attempt_id = data.save_attempt(user_id, attempt.exercise_id, result["correct"], attempt.duration_seconds)
    return {
        "attempt_id": attempt_id,
        "correct": result["correct"],
        "feedback": result["feedback"],
        "progress": data.get_progress(user_id),
        **answer_feedback.grammar_review(user_id, course.EXERCISES.get(attempt.exercise_id),
                                         attempt.answer, result["correct"]),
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
    avatar: Optional[str] = Field(default=None, min_length=1, max_length=32)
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


class Addition(Selection):
    relative: bool = Field(False, strict=True)


class DictionaryWord(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    word: str = Field(strict=True, min_length=1, max_length=240)


class WordDetails(DictionaryWord):
    include_example: bool = Field(True, strict=True)


class CardAnswer(DictionaryWord):
    level: int = Field(strict=True, ge=1, le=4)
    duration_seconds: int = Field(default=0, strict=True, ge=0, le=3600)


@app.exception_handler(vocabulary.MissingWord)
async def missing_word(request, error):
    return JSONResponse({"detail": "Этого слова нет в твоём списке."}, status_code=404)


@app.post("/api/vocabulary/remove")
def remove_word(item: DictionaryWord, user_id: int = Depends(current_user)):
    return vocabulary.remove_word(item.word, user_id)


@app.post("/api/vocabulary/details")
def word_details(item: WordDetails, user_id: int = Depends(current_user)):
    return vocabulary.details(item.word, user_id, item.include_example)


@app.get("/api/cards")
def review_cards(user_id: int = Depends(current_user)):
    return vocabulary.cards(user_id)


@app.post("/api/cards/answer")
def rate_card(item: CardAnswer, user_id: int = Depends(current_user)):
    result = vocabulary.answer_card(item.word, item.level, user_id)
    if not result["saved"]:
        raise HTTPException(409, "Этой карточки уже нет в очереди на повторение.")
    # Самооценка задаёт расписание повторений и не является проверкой ответа.
    data.save_activity(user_id, "flashcards", item.duration_seconds)
    return result


@app.post("/api/vocabulary")
def add_to_vocabulary(selection: Addition, user_id: int = Depends(current_user)):
    if selection.relative:
        return vocabulary.add_word(selection.text, user_id, relative=True)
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
    listing = vocabulary.get_words(user_id)
    for card in listing["cards"] + listing.get("relatives", []):
        if card["word"] == word:
            return audio_response(word)
    raise HTTPException(404, "Слова нет в словаре.")


def practice_draft_key(request: Request, user_id: int):
    # Даже первый запрос гостя уже имеет номер сеанса, но cookie ещё в ответе.
    token = getattr(request.state, "demo_token", None) or request.cookies.get(COOKIE)
    if not token:
        return ""
    return sha256(f"multilingo:practice-draft:{user_id}:{token}".encode()).hexdigest()


def check_practice_session(request: Request, user_id: int, draft_key: str | None):
    # Вкладка могла пропустить уведомление о смене пользователя. Старые клиенты
    # не передают маркер, авторизацию по-прежнему проверяет current_user.
    if draft_key is not None and draft_key != practice_draft_key(request, user_id):
        raise HTTPException(409, "Your session changed. Reload this page before submitting an answer.")


@app.get("/api/practice/history")
def practice_history(request: Request, response: Response, user_id: int = Depends(current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    return {**data.get_practice_history(user_id), "draft_key": practice_draft_key(request, user_id)}


@app.post("/api/listening/{key}/check")
def check_listening(key: str, attempt: listening.Submission, request: Request, response: Response,
                    user_id: int = Depends(current_user)):
    check_practice_session(request, user_id, attempt.draft_key)
    result = listening.check(key, attempt)
    data.save_activity(user_id, "listening", attempt.duration_seconds, result["score"], result["total"])
    data.record_listening(user_id, key, result["score"], result["total"])
    response.headers["Cache-Control"] = "no-store"
    return result


@app.get("/api/speaking")
def speech(user_id: int = Depends(current_user)):
    return speaking.get_prompt(user_id)


@app.get("/api/speaking/interviews")
def interviews(user_id: int = Depends(current_user)):
    return list(speaking.interviews().values())


def question_text(variant_id: int, number: int):
    variant = speaking.interviews().get(variant_id)
    if not variant or not 1 <= number <= len(variant["questions"]):
        raise HTTPException(404, "Вопрос не найден.")
    return variant["questions"][number - 1]


@app.get("/api/speaking/interviews/{variant_id}/audio/{number}")
def interview_question(variant_id: int, number: int, user_id: int = Depends(current_user)):
    return audio_response(speaking.for_voice(question_text(variant_id, number)))


@app.get("/api/speaking/audio/{clip}")
def listen(clip: Literal["line", "example", "station"], user_id: int = Depends(current_user)):
    # Только готовые реплики задания. Текст и имена файлов от клиента не принимаем.
    text = "station" if clip == "station" else speaking.get_prompt(user_id)[clip]
    return audio_response(text)


@app.post("/api/speaking/transcribe")
async def recognize(request: Request, response: Response, user_id: int = Depends(current_user),
                    variant_id: int | None = None, number: int | None = None,
                    duration_seconds: int | None = Query(default=None, ge=1, le=3600),
                    ai_check: bool = False):
    # Диктовка в словаре тоже использует распознавание, но не относится к интервью.
    if ai_check or variant_id is not None or number is not None or duration_seconds is not None:
        if variant_id is None or number is None or duration_seconds is None:
            raise HTTPException(422, "Для интервью нужны вариант, номер вопроса и время ответа.")
        # Старая страница разрешала запись без передачи расшифровки в GigaChat.
        if not ai_check:
            raise HTTPException(409, "Interview checks have changed. Reload the page before recording again.")
        check_practice_session(request, user_id, request.headers.get("X-Practice-Draft"))
        question = question_text(variant_id, number)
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
    if ai_check:
        # Для истории важен распознанный ответ. Оценка модели появится позже.
        await run_in_threadpool(data.record_interview_question, user_id, variant_id, number)
        ticket = answer_feedback.start_interview(user_id, f"{variant_id}:{number}", question, text,
                                                  duration_seconds, data.save_activity)
        return {"text": text, "ticket": ticket}
    return {"text": text}


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket: str = Field(pattern=r"^[a-zA-Z0-9_-]{32}$")


@app.post("/api/grammar/feedback")
async def grammar_feedback(payload: FeedbackRequest, response: Response, user_id: int = Depends(current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    return {"explanation": await answer_feedback.grammar_result(user_id, payload.ticket)}


@app.post("/api/speaking/feedback")
async def interview_feedback(payload: FeedbackRequest, response: Response, user_id: int = Depends(current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    return {"feedback": await answer_feedback.interview_result(user_id, payload.ticket)}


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
    duration_seconds: int = Field(strict=True, ge=0, le=3600)


@app.post("/api/games/wordblast/check")
def check_wordblast(attempt: WordBlastCheck, user_id: int = Depends(current_user)):
    try:
        saved = games.finish_wordblast(user_id, attempt.round_id, attempt.letters,
                                       attempt.duration_seconds, data.save_activity)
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
        return games.crossword_round(cards, hidden=vocabulary.hidden_words(user_id))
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
