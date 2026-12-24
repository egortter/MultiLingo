"""Задания ЕГЭ. Запись берём из комплекта, отдельные строки озвучивает Audio."""
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from parts import voice
from parts.listening_bank import Exercise, load_bank

router = APIRouter(prefix="/api/listening")


@lru_cache(maxsize=1)
def _bank():
    try:
        items = load_bank()
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "Не удалось прочитать материалы аудирования.") from exc
    if not items:
        raise HTTPException(503, "Для аудирования добавь папку eng_1_9 из репозитория.")
    return items


def _exercise(key: str) -> Exercise:
    item = _bank().get(key)
    if not item:
        raise HTTPException(404, "Такого задания нет.")
    return item


@router.get("")
def catalog():
    # Только публичные поля. Пути к файлам и ключи остаются в Python.
    return [
        {"id": key, "block": item.block, "number": item.number,
         "instruction": item.instruction, "statements": item.statements, "questions": item.questions}
        for key, item in _bank().items()
    ]


@router.head("/{key}/recording", include_in_schema=False)
@router.get("/{key}/recording")
def recording(key: str):
    # FileResponse поддерживает перемотку по заголовку Range.
    return FileResponse(_exercise(key).audio, media_type="audio/mpeg")


def lines(item: Exercise) -> dict[str, str]:
    clips = {f"s{i}": text for i, text in enumerate(item.statements, 1)}
    for n, question in enumerate(item.questions, 3):
        clips[f"q{n}"] = question.text
        for i, option in enumerate(question.options, 1):
            clips[f"q{n}-{i}"] = option
    return clips


@router.get("/{key}/voice/{line}")
def read_line(key: str, line: str):
    text = lines(_exercise(key)).get(line)
    if text is None:
        raise HTTPException(404, "Такой реплики нет.")
    # Озвучиваем только строки из упражнения. Исходный MP3 от TTS не зависит.
    spoken = text.replace("’", "'").replace("‘", "'").strip(".… ")
    try:
        wav = voice.synthesize(spoken)
    except RuntimeError:
        raise HTTPException(503, "Озвучка текста недоступна. Основную запись можно слушать.") from None
    return Response(wav, media_type="audio/wav")


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: list[StrictInt] = Field(min_length=6, max_length=7)


@router.post("/{key}/check")
def check(key: str, attempt: Submission, response: Response):
    item = _exercise(key)
    values = attempt.answers
    maximum = 7 if item.block == "1" else 3
    if len(values) != len(item.answers) or any(v < 1 or v > maximum for v in values):
        raise HTTPException(422, "Выбери один вариант для каждого ответа.")
    if item.block == "1" and len(set(values)) != len(values):
        raise HTTPException(422, "Каждое утверждение можно использовать только один раз.")
    response.headers["Cache-Control"] = "no-store"
    return {
        "score": sum(a == b for a, b in zip(values, item.answers)),
        "total": len(item.answers),
        "correct": item.answers,
    }
