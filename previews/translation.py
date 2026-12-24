"""Local translation practice with the course checker, without accounts or progress."""
import argparse
from base64 import b64encode
import json
from pathlib import Path
import secrets
import sys
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "web_demo/static"
sys.path.insert(0, str(ROOT / "web_demo"))
from parts import course, lesson_tasks

ADDRESS = "127.0.0.1"
PORT = 18766
ORIGIN = f"http://{ADDRESS}:{PORT}"
KEY = secrets.token_urlsafe(32)
PERSONAL = dict(lesson_tasks._adapt("translate_sentence", {
    "russian_sentence": "Я играю в видеоигры каждый вечер после школы.",
    "correct_english": "I play video games every evening after school.",
}, "Video games", "Present simple", {}), exercise_id=7)
TASKS = [
    dict(number=7, label="Video games · B1 · Writing · Task 7 of 8", source=PERSONAL["passage"]),
    dict(number=110, label="Travel · Writing · Task 10 of 11", source=course.EXERCISES[110]["passage"]),
]


def page():
    def asset(name, mime):
        encoded = b64encode((STATIC / "assets" / name).read_bytes()).decode("ascii")
        return f"data:{mime};base64,{encoded}"

    styles = "\n".join((STATIC / "src" / name).read_text(encoding="utf-8")
                       for name in ("style.css", "course.css"))
    for name in ("onest-latin.woff2", "onest-cyrillic.woff2"):
        styles = styles.replace("../assets/" + name, asset(name, "font/woff2"))
    html = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    return (html.replace("/* COURSE_STYLES */", styles)
            .replace("{{flight}}", asset("lesson-flight.svg", "image/svg+xml"))
            .replace("{{tasks}}", json.dumps(TASKS, ensure_ascii=False))
            .replace("{{origin}}", ORIGIN).replace("{{key}}", KEY))


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def local_only(request: Request, call_next):
    if request.headers.get("host") != f"{ADDRESS}:{PORT}":
        return PlainTextResponse("Local preview only", status_code=400)
    origin = request.headers.get("origin")
    if origin not in (None, ORIGIN, "null"):
        return Response(status_code=403)
    # A local HTML file sends Origin: null. Only the check endpoint allows this
    # origin. The form carries a random per-run key. Do not expose it over CORS.
    from_file = request.url.path == "/check" and origin == "null"
    if from_file and request.method == "OPTIONS":
        response = Response(status_code=204)
        response.headers["Access-Control-Allow-Methods"] = "POST"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Preview"
        response.headers["Access-Control-Allow-Private-Network"] = "true"
    else:
        response = await call_next(request)
    if from_file:
        response.headers["Access-Control-Allow-Origin"] = "null"
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.get("/", response_class=HTMLResponse)
def exercise():
    return page()


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    number: Literal[7, 110]
    answer: str = Field(min_length=1, max_length=1000)


@app.post("/check")
def check(value: Answer, request: Request):
    if not secrets.compare_digest(request.headers.get("x-preview", "").encode(), KEY.encode()):
        raise HTTPException(403, "Reopen the exercise to continue.")
    try:
        if value.number == 7:
            result = lesson_tasks.check(PERSONAL, value.answer, ai_check=True)
        else:
            result = course.check_answer(None, 110, value.answer, ai_check=True)
    except ValueError:
        raise HTTPException(422, "Enter your translation in English.") from None
    return {"correct": result["correct"], "feedback": result["feedback"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, help="Also write a local copy of the input form")
    args = parser.parse_args()
    if args.html:
        args.html.write_text(page(), encoding="utf-8")
    uvicorn.run(app, host=ADDRESS, port=PORT, access_log=False)
