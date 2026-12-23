"""Персональные уроки. У фоновой сборки нет доступа к сеансу браузера."""
import json
import logging
import os
import threading
from typing import Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from parts import lesson_generation, lesson_tasks

logger = logging.getLogger(__name__)
ROUTE = "/api/my-lessons"


def initialize(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS personal_lessons (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            source TEXT NOT NULL CHECK(source IN ('sample','generated')),
            status TEXT NOT NULL CHECK(status IN ('queued','building','ready','failed')),
            level TEXT, topic TEXT, grammar TEXT, content TEXT,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            ready_at TEXT,
            UNIQUE(id,user_id)
        )""")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS one_build_per_user ON personal_lessons(user_id)
                  WHERE source='generated' AND status IN ('queued','building')""")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS one_example_per_user ON personal_lessons(user_id)
                  WHERE source='sample'""")
    db.execute("CREATE INDEX IF NOT EXISTS lessons_by_owner ON personal_lessons(user_id,id DESC)")
    db.execute("""
        CREATE TABLE IF NOT EXISTS lesson_attempts (
            attempt_id INTEGER PRIMARY KEY REFERENCES attempts(id) ON DELETE CASCADE,
            lesson_id INTEGER NOT NULL, user_id INTEGER NOT NULL, exercise_id INTEGER NOT NULL,
            FOREIGN KEY(lesson_id,user_id) REFERENCES personal_lessons(id,user_id) ON DELETE CASCADE
        )""")
    db.execute("CREATE INDEX IF NOT EXISTS tasks_by_lesson ON lesson_attempts(user_id,lesson_id,exercise_id)")


def save_lesson(db, lesson_id, uid, lesson):
    db.execute("""
        UPDATE personal_lessons SET status='ready',content=?,level=?,topic=?,grammar=?,
               ready_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
        WHERE id=? AND user_id=? AND status='building'
    """, (json.dumps(lesson, ensure_ascii=False), lesson["level"], lesson["topic"],
          lesson["grammar"], lesson_id, uid))


def list_lessons(db, uid, enabled):
    # На сайте виден один урок текущего уровня. Прежние записи остаются в БД.
    level = db.execute("SELECT english_level FROM users WHERE id=?", (uid,)).fetchone()[0]
    rows = db.execute("""
        SELECT l.id,l.source,l.level,l.topic,l.grammar,
               json_extract(l.content,'$.words') AS glossary,
               json_array_length(l.content,'$.exercises') AS total,
               COUNT(DISTINCT CASE WHEN a.score=1 THEN t.exercise_id END) AS solved
        FROM personal_lessons l LEFT JOIN lesson_attempts t ON l.id=t.lesson_id AND t.user_id=l.user_id
        LEFT JOIN attempts a ON t.attempt_id=a.id AND a.user_id=l.user_id
        WHERE l.id=(
            SELECT id FROM personal_lessons
            WHERE user_id=? AND source='generated' AND status='ready' AND level=?
            ORDER BY id DESC LIMIT 1
        )
        GROUP BY l.id
    """, (uid, level)).fetchall()
    lessons = []
    for row in rows:
        meta = dict(row)
        meta["words"] = json.loads(meta.pop("glossary"))
        lessons.append(meta)
    state = db.execute("""SELECT status FROM personal_lessons WHERE user_id=? AND source='generated'
                          ORDER BY id DESC LIMIT 1""", (uid,)).fetchone()
    status = state[0] if state else "empty"
    if status == "ready" and not lessons:
        status = "empty"
    if status in ("building", "queued"):
        status = "generating"
    return {"lessons": lessons, "status": status, "can_generate": enabled, "profile_level": level}


def load(db, uid, lesson_id):
    row = db.execute("""SELECT source,content FROM personal_lessons
                        WHERE id=? AND user_id=? AND source='generated' AND status='ready'""",
                     (lesson_id, uid)).fetchone()
    if not row:
        raise HTTPException(404, "Lesson unavailable. Choose a lesson from your course.")
    return dict(json.loads(row["content"]), source=row["source"], id=lesson_id)


class Queue:
    """Один потребитель у веб-службы, очередь сохраняется в SQLite между запусками."""
    def __init__(self, backend):
        self.connect = backend.get_connection
        self.lock = threading.Lock()
        self.thread = None

    def wake(self):
        with self.lock:
            if self.thread is None or not self.thread.is_alive():
                self.thread = threading.Thread(target=self._run, daemon=True, name="personal-lessons")
                self.thread.start()

    def _run(self):
        while True:
            # Освобождаем блокировку и соединение до сетевых вызовов.
            with self.lock, self.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute("""SELECT id,user_id FROM personal_lessons
                                    WHERE status='queued' ORDER BY id LIMIT 1""").fetchone()
                if not row:
                    self.thread = None
                    return
                lid, uid = row
                db.execute("UPDATE personal_lessons SET status='building' WHERE id=?", (lid,))
            try:
                stage = "generation"
                raw = lesson_generation.generate(self.connect, uid)
                stage = "validation"
                lesson = lesson_tasks.normalize(raw)
                stage = "database"
                with self.connect() as db:
                    save_lesson(db, lid, uid, lesson)
            except Exception as error:
                # Не логируем содержимое профиля, ответ модели и текст задания.
                logger.warning("Personal lesson unavailable at %s (%s)", stage, type(error).__name__)
                with self.connect() as db:
                    db.execute("UPDATE personal_lessons SET status='failed' WHERE id=? AND status='building'", (lid,))


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    exercise_id: int = Field(strict=True, gt=0, le=9)
    duration_seconds: int = Field(default=0, strict=True, ge=0, le=3600)
    answer: str | list[str] = Field(min_length=1, max_length=1000)


class Empty(BaseModel):
    model_config = ConfigDict(extra="forbid")


def install(app, current_user, backend):
    connect = backend.get_connection
    enabled = os.getenv("MULTILINGO_LOOPBACK_TEST") != "1" and os.getenv("MULTILINGO_LOCAL_ONLY") != "1"
    queue = Queue(backend)
    with connect() as db:
        initialize(db)
        # На VPS один процесс сайта. Незавершённый запрос мог быть прерван при обновлении.
        db.execute("UPDATE personal_lessons SET status='queued' WHERE status='building'")
        pending = db.execute("SELECT 1 FROM personal_lessons WHERE status='queued' LIMIT 1").fetchone()
    if enabled and pending:
        queue.wake()

    @app.get(ROUTE)
    def mine(uid: int = Depends(current_user)):
        with connect() as db:
            return list_lessons(db, uid, enabled)

    @app.post(ROUTE, status_code=202)
    def start(body: Optional[Empty] = None, uid: int = Depends(current_user)):
        if not enabled:
            raise HTTPException(503, "Lesson generation is unavailable in this preview.")
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            current = list_lessons(db, uid, enabled)
            if current["lessons"]:
                lesson = current["lessons"][0]
                if lesson["solved"] < lesson["total"]:
                    return current
            db.execute("""INSERT OR IGNORE INTO personal_lessons(user_id,source,status)
                          VALUES (?,'generated','queued')""", (uid,))
            result = list_lessons(db, uid, enabled)
        queue.wake()
        return result

    @app.get(ROUTE + "/{lesson_id}")
    def details(lesson_id: int, uid: int = Depends(current_user)):
        with connect() as db:
            lesson = load(db, uid, lesson_id)
            solved = {r[0] for r in db.execute("""
                SELECT t.exercise_id FROM lesson_attempts t JOIN attempts a
                  ON t.attempt_id=a.id AND t.user_id=a.user_id
                WHERE t.user_id=? AND t.lesson_id=? AND a.score=1""", (uid, lesson_id))}
        lesson["exercises"] = [dict(lesson_tasks.public(t), solved=t["exercise_id"] in solved)
                               for t in lesson["exercises"]]
        return lesson

    @app.post(ROUTE + "/{lesson_id}/attempts")
    def attempt(lesson_id: int, payload: Answer, uid: int = Depends(current_user)):
        with connect() as db:
            lesson = load(db, uid, lesson_id)
        task = next((t for t in lesson["exercises"] if t["exercise_id"] == payload.exercise_id), None)
        if task is None:
            raise HTTPException(404, "This task does not belong to your lesson.")
        try:
            result = lesson_tasks.check(task, payload.answer)
        except ValueError:
            raise HTTPException(422, "Check the format of your answer.") from None
        record = backend.AttemptCreate(
            activity_type=result["activity_type"], observations=result["observations"],
            score=int(result["correct"]), max_score=1, duration_seconds=payload.duration_seconds,
        )
        saved = backend.create_attempt(record, user={"id": uid})
        with connect() as db:
            db.execute("""INSERT INTO lesson_attempts(attempt_id,lesson_id,user_id,exercise_id)
                          VALUES(?,?,?,?)""", (saved["id"], lesson_id, uid, payload.exercise_id))
        return {"correct": result["correct"], "feedback": result["feedback"]}
