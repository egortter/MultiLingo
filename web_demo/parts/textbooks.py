"""Finite practice sets. Assignments and corrections never change course scores."""
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import secrets
import sqlite3
from threading import Lock
from typing import Literal, Optional

from fastapi import Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from parts import textbook_progress
from parts.textbook_sources import source_link, workbook_link

Level = Literal["A1", "A2", "B1", "B2", "C1", "C2"]
LEVELS = ("A1", "A2", "B1", "B2", "C1", "C2")
PUBLIC = ("id", "title", "topic", "activity", "question", "choices", "rule", "example", "source")
HERE = Path(__file__).parent


class Next(BaseModel):
    model_config = ConfigDict(extra="forbid")
    level: Level
    review: bool = Field(default=False, strict=True)
    id: Optional[str] = Field(default=None, min_length=1, max_length=64)
    replace_attempt: Optional[str] = Field(default=None, min_length=1, max_length=64)


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    level: Level
    id: str = Field(min_length=1, max_length=64)
    attempt: str = Field(min_length=1, max_length=64)
    choice: int = Field(strict=True, ge=0, le=2)
    duration_seconds: int = Field(default=0, strict=True, ge=0, le=3600)


def load_bank():
    bank = {level: {} for level in LEVELS}
    ids, questions = set(), set()
    for row in json.loads((HERE / "textbook_tasks.json").read_text(encoding="utf-8")):
        question = " ".join(row["question"].casefold().split())
        if (row["id"] in ids or question in questions or row["level"] not in bank
                or not all(row.get(k) for k in (*PUBLIC, "why", "interest", "reference"))
                or row.get("activity") not in {"grammar", "vocabulary"}
                or len(row["choices"]) != 3 or len(set(row["choices"])) != 3
                or type(row["answer"]) is not int or row["answer"] not in range(3)):
            raise ValueError(f"Invalid textbook task {row['id']}")
        ids.add(row["id"])
        questions.add(question)
        tasks = bank[row["level"]]
        row["workbook"] = workbook_link(row["level"], len(tasks) + 1)
        tasks[row["id"]] = row
    return bank


def choose(tasks, history, profile, uid, review):
    """Keep a pending question across tabs. Rotate contexts before revisiting one."""
    for event in history:
        if event["choice"] is None:
            return tasks[event["task"]], event
    if review:
        # Oldest outstanding error first. A failed retry moves to the back.
        for event in reversed(history):
            if not event["correct"]:
                return tasks[event["task"]], None
        return None, None
    seen = {e["task"] for e in history}
    recent = [tasks[e["task"]] for e in history[:3]]
    interests = set(profile.get("interests") or ())
    goal = profile.get("goal")

    def rank(task):
        context = task["interest"]
        repeats = sum(3 - i for i, t in enumerate(recent) if t["interest"] == context)
        same_skill = any(t["topic"] == task["topic"] for t in recent[:2])
        affinity = 2 if context in interests else int(context == goal)
        # Stable tie-breaker keeps the preview aligned with the next assignment.
        tie = sha256(f"{uid}/{task['id']}".encode()).digest()
        return repeats, same_skill, -affinity, tie

    unseen = (task for key, task in tasks.items() if key not in seen)
    return min(unseen, key=rank, default=None), None


class Practice:
    def __init__(self, data):
        self.data = data
        self.bank = load_bank()
        self.backend = getattr(data, "backend", None)
        if self.backend is None:
            # Only the standalone guest demo uses an in-memory database.
            self.guest = sqlite3.connect(":memory:", check_same_thread=False)
            self.guest.row_factory = sqlite3.Row
            self.lock = Lock()
        with self.connection() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS textbook_practice (
                    sequence INTEGER PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    level TEXT NOT NULL, task TEXT NOT NULL, attempt TEXT NOT NULL,
                    review INTEGER NOT NULL, choice INTEGER, correct INTEGER,
                    UNIQUE(user_id, level, task)
                )
            """)
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS textbook_one_pending
                          ON textbook_practice(user_id, level) WHERE choice IS NULL""")

            if self.backend is not None:
                textbook_progress.initialize(db)

    @contextmanager
    def connection(self):
        if self.backend is not None:
            with self.backend.get_connection() as db:
                yield db
        else:
            with self.lock, self.guest as db:
                yield db

    def state(self, uid, level=None, request=None, exercise=None):
        profile = self.data.get_profile(uid) or {}
        default = profile.get("english_level")
        if default not in LEVELS:
            default = "A1"
        level = request.level if request else level or default
        tasks = self.bank[level]
        with self.connection() as db:
            if request:
                # Transactions serialize assignments from multiple tabs or workers.
                db.execute("BEGIN IMMEDIATE")
            history = db.execute("""
                SELECT task, attempt, review, choice, correct FROM textbook_practice
                WHERE user_id = ? AND level = ? ORDER BY sequence DESC
            """, (uid, level)).fetchall()
            history = [e for e in history if e["task"] in tasks]
            pending = next((e for e in history if e["choice"] is None), None)
            answered = {e["task"]: e for e in history if e["choice"] is not None}
            finished = set(answered)
            if pending and pending["review"]:
                finished.add(pending["task"])
            completed = sum(e["choice"] is not None or e["review"] == 1 for e in history)
            mistakes = sum(e["correct"] == 0 for e in history)
            response = dict(level=level, profile_level=default, total=len(tasks),
                            completed=completed, mistakes=mistakes, task=None,
                            review=False, assigned=False, result=None)
            if isinstance(request, Answer):
                event = next((e for e in history if e["task"] == request.id), None)
                if (not event or event["attempt"] != request.attempt
                        or event["choice"] not in (None, request.choice)):
                    raise HTTPException(409, "Refresh practice to see your current question.")
                task = tasks[request.id]
                correct = request.choice == task["answer"]
                if event["choice"] is None:
                    if self.backend is not None:
                        textbook_progress.record(self.backend, db, uid, task, request,
                                                 correct, event["review"])
                    db.execute("""
                        UPDATE textbook_practice SET choice=?, correct=?
                        WHERE user_id=? AND level=? AND task=? AND attempt=?
                    """, (request.choice, int(correct), uid, level, request.id, request.attempt))
                    if event["review"]:
                        response["mistakes"] -= int(correct)
                    else:
                        response["completed"] += 1
                        response["mistakes"] += int(not correct)
                finished.add(task["id"])
                response.update(review=bool(event["review"]),
                                result=dict(correct=correct, answer=task["answer"], why=task["why"]))
            else:
                review = isinstance(request, Next) and request.review
                if review and completed < len(tasks):
                    raise HTTPException(409, "Finish the new questions before reviewing mistakes.")
                selected = request.id if isinstance(request, Next) else exercise
                if selected:
                    if selected not in tasks or review:
                        raise HTTPException(422, "Choose an exercise from this level.")
                    task = tasks[selected]
                    event = pending if pending and pending["task"] == selected else None
                    if selected in answered:
                        if request:
                            raise HTTPException(409, "This exercise has already been checked.")
                        past = answered[selected]
                        response.update(choice=past["choice"], result=dict(
                            correct=bool(past["correct"]), answer=task["answer"], why=task["why"]))
                    elif pending and not event:
                        if request is None:
                            response["replace_attempt"] = pending["attempt"]
                        elif pending["review"] or request.replace_attempt != pending["attempt"]:
                            raise HTTPException(409, "Your open exercise changed. Refresh the lesson.")
                        else:
                            # Only abandon an ungraded assignment the caller actually saw.
                            # BEGIN IMMEDIATE covers both removal and the new assignment.
                            db.execute("""DELETE FROM textbook_practice WHERE user_id=? AND level=?
                                          AND task=? AND attempt=? AND choice IS NULL AND review=0""",
                                       (uid, level, pending["task"], pending["attempt"]))
                else:
                    task, event = choose(tasks, history, profile, uid, review)
                if event is not None:
                    review = bool(event["review"])
                elif isinstance(request, Next) and task:
                    attempt = secrets.token_urlsafe(18)
                    # Keep one row per task. On review retain its outstanding error
                    # and use a new sequence so other mistakes come first next time.
                    if review:
                        db.execute("""DELETE FROM textbook_practice
                                      WHERE user_id=? AND level=? AND task=? AND correct=0""",
                                   (uid, level, task["id"]))
                    db.execute("""
                        INSERT INTO textbook_practice(user_id, level, task, attempt, review, correct)
                        VALUES(?, ?, ?, ?, ?, ?)
                    """, (uid, level, task["id"], attempt, int(review), 0 if review else None))
                    event = {"attempt": attempt}
                response.update(review=review, assigned=event is not None)
            response["exercises"] = [
                dict(id=t["id"], title=t["title"], topic=t["topic"], source=t["source"],
                     activity=t["activity"], done=t["id"] in finished)
                for t in tasks.values()
            ]
            if task is None:
                return response
            response["task"] = {key: task[key] for key in PUBLIC}
            response["task"]["workbook"] = task["workbook"]
            response["task"]["link"] = source_link(task)
            if event is not None:
                response["task"]["attempt"] = event["attempt"]
            return response


def install(app, current_user, data):
    practice = Practice(data)
    app.state.textbook_bank = practice.bank

    @app.get("/api/textbooks")
    def preview(response: Response, level: Optional[Level] = None, exercise: Optional[str] = None,
                uid: int = Depends(current_user)):
        response.headers["Cache-Control"] = "private, no-store"
        return practice.state(uid, level, exercise=exercise)

    @app.post("/api/textbooks/next")
    def start(body: Next, uid: int = Depends(current_user)):
        return practice.state(uid, request=body)

    @app.post("/api/textbooks/answer")
    def answer(body: Answer, uid: int = Depends(current_user)):
        return practice.state(uid, request=body)
