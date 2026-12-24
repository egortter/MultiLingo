"""Персональные уроки. У фоновой сборки нет доступа к сеансу браузера."""
import json
import logging
import os
import sys
import threading
from typing import Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from parts import answer_feedback, lesson_generation, lesson_tasks, word_store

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
    # У прежних уроков нет предшественника. Данные и номера попыток сохраняются.
    if "previous_lesson_id" not in {row[1] for row in db.execute("PRAGMA table_info(personal_lessons)")}:
        db.execute("ALTER TABLE personal_lessons ADD COLUMN previous_lesson_id INTEGER")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS one_successor
                  ON personal_lessons(user_id,previous_lesson_id)
                  WHERE previous_lesson_id IS NOT NULL AND status!='failed'""")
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


def visible_content(db, uid, content):
    """Слово могли скрыть после сборки урока. Номера заданий и историю не меняем."""
    lesson = json.loads(content)
    hidden = word_store.hidden_words(db, uid)
    if hidden:
        lesson["words"] = [w for w in lesson["words"] if not lesson_tasks.is_hidden_word(w["word"], hidden)]
        # У пар проверяем английские слова, у выбора ответа — все варианты.
        # Случайные упоминания в текстах чтения и грамматики не мешают занятию.
        lesson["exercises"] = [
            task for task in lesson["exercises"]
            if task["activity_type"] != "vocabulary" or not any(
                lesson_tasks.is_hidden_word(w, hidden) for w in (task.get("words") or task["choices"])
            )
        ]
    return lesson


def summary(db, uid, lid):
    row = db.execute("""
        SELECT l.id,l.source,l.level,l.topic,l.grammar,l.content,
               json_group_array(DISTINCT t.exercise_id) FILTER (WHERE a.score=1) AS solved_ids,
               COUNT(a.id) AS attempts
        FROM personal_lessons l LEFT JOIN lesson_attempts t ON l.id=t.lesson_id AND t.user_id=l.user_id
        LEFT JOIN attempts a ON t.attempt_id=a.id AND a.user_id=l.user_id
        WHERE l.id=? AND l.user_id=? AND l.source='generated' AND l.status='ready'
        GROUP BY l.id
    """, (lid, uid)).fetchone()
    if not row:
        return None
    item = dict(row)
    lesson = visible_content(db, uid, item.pop("content"))
    available = {task["exercise_id"] for task in lesson["exercises"]}
    item["words"] = lesson["words"]
    item["total"] = len(available)
    item["solved"] = len(available.intersection(json.loads(item.pop("solved_ids"))))
    item["started"] = bool(item.pop("attempts"))
    return item


def unfinished(item):
    return item and item["solved"] < item["total"]


def unfinished_previous(db, uid, row):
    if row["previous_lesson_id"] is None:
        return None
    # Возврат слова не должен закрыть следующий урок, если ученик уже начал его.
    # При открытии запускается подготовка следующего урока ещё до первого ответа.
    if db.execute("""
        SELECT 1 FROM lesson_attempts WHERE user_id=:uid AND lesson_id=:lid
        UNION ALL
        SELECT 1 FROM personal_lessons WHERE user_id=:uid AND previous_lesson_id=:lid
        LIMIT 1
    """, {"uid": uid, "lid": row["id"]}).fetchone():
        return None
    previous = summary(db, uid, row["previous_lesson_id"])
    return previous if unfinished(previous) else None


def list_lessons(db, uid, enabled):
    """Пока ученик занимается, даже полностью готовый следующий урок остаётся в очереди."""
    level = db.execute("SELECT english_level FROM users WHERE id=?", (uid,)).fetchone()[0]
    level = level if level in lesson_generation.LEVELS else "A1"
    recent = db.execute("""
        SELECT id,status,previous_lesson_id FROM personal_lessons
        WHERE user_id=? AND source='generated' AND level=? ORDER BY id DESC LIMIT 1
    """, (uid, level)).fetchone()
    response = {"profile_level": level, "can_generate": enabled, "lessons": [],
                "status": "empty", "next_status": None}
    if not recent:
        return response
    state = recent["status"]
    if state in ("queued", "building"):
        state = "generating"
    previous = unfinished_previous(db, uid, recent)
    if previous and previous["level"] == level:
        return dict(response, lessons=[previous], status="ready", next_status=state)
    if state == "ready":
        current = summary(db, uid, recent["id"])
        if unfinished(current):
            response.update(status="ready", lessons=[current])
    else:
        response["status"] = state
    return response


def load(db, uid, lesson_id):
    row = db.execute("""SELECT id,source,content,previous_lesson_id FROM personal_lessons
                        WHERE id=? AND user_id=? AND source='generated' AND status='ready'""",
                     (lesson_id, uid)).fetchone()
    if not row or unfinished_previous(db, uid, row):
        raise HTTPException(404, "Lesson unavailable. Choose a lesson from your course.")
    return dict(visible_content(db, uid, row["content"]), source=row["source"], id=lesson_id)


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
                row = db.execute("""SELECT id,user_id,level FROM personal_lessons
                                    WHERE status='queued' ORDER BY id LIMIT 1""").fetchone()
                if not row:
                    self.thread = None
                    return
                lid, uid, level = row
                db.execute("UPDATE personal_lessons SET status='building' WHERE id=?", (lid,))
            try:
                stage = "generation"
                raw = lesson_generation.generate(self.connect, uid)
                stage = "validation"
                lesson = lesson_tasks.normalize(raw)
                if level and level != lesson["level"]:
                    raise ValueError("Profile level changed during generation")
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
    ai_check: bool = Field(default=False, strict=True)


class Empty(BaseModel):
    model_config = ConfigDict(extra="forbid")


def install(app, current_user, backend, get_profile):
    connect = backend.get_connection
    enabled = ("--check" not in sys.argv and os.getenv("MULTILINGO_LOOPBACK_TEST") != "1"
               and os.getenv("MULTILINGO_LOCAL_ONLY") != "1")
    queue = Queue(backend)
    with connect() as db:
        initialize(db)
        # На VPS один процесс сайта. Незавершённый запрос мог быть прерван при обновлении.
        db.execute("UPDATE personal_lessons SET status='queued' WHERE status='building'")
        db.execute("""UPDATE personal_lessons SET level=(SELECT english_level FROM users WHERE id=user_id)
                      WHERE status='queued' AND level IS NULL""")
        pending = db.execute("SELECT 1 FROM personal_lessons WHERE status='queued' LIMIT 1").fetchone()
    if enabled and pending:
        queue.wake()

    def prepare(uid, *, opened=None, retry=False, profile_saved=False):
        if not enabled:
            with connect() as db:
                return list_lessons(db, uid, False)

        with connect() as db:
            # Две вкладки могут одновременно войти, открыть задание или отправить ответ.
            db.execute("BEGIN IMMEDIATE")
            state = list_lessons(db, uid, True)
            level = state["profile_level"]
            if opened is not None:
                load(db, uid, opened)
            # Уровень изменился. Устаревший ответ не должен занять место нового урока.
            db.execute("""UPDATE personal_lessons SET status='failed',level=NULL
                          WHERE user_id=? AND status IN ('queued','building') AND level<>?""",
                       (uid, level))
            current = state["lessons"][0] if state["lessons"] else None
            previous = None
            if current:
                if opened is not None and current["id"] != opened:
                    return state
                if state["next_status"] in ("ready", "generating"):
                    return state
                if state["next_status"] == "failed":
                    if not retry:
                        return state
                elif opened is None and not current["started"]:
                    return state
                previous = current["id"]
            elif opened is not None or state["status"] == "generating":
                return state
            elif state["status"] == "failed" and not retry:
                return state
            elif not profile_saved and not db.execute(
                    "SELECT 1 FROM personal_lessons WHERE user_id=? AND source='generated' LIMIT 1",
                    (uid,)).fetchone() and not (get_profile(uid).keys() - {"avatar"}):
                return dict(state, needs_profile=True)
            db.execute("""INSERT INTO personal_lessons(user_id,source,status,level,previous_lesson_id)
                          VALUES (?,'generated','queued',?,?)""", (uid, level, previous))
            result = list_lessons(db, uid, True)
        queue.wake()
        return result

    def on_entry(uid, *, profile_saved=False):
        # Сбой подготовки урока не отменяет вход, запись анкеты или принятую попытку.
        if enabled:
            try:
                prepare(uid, profile_saved=profile_saved)
            except Exception as error:
                logger.warning("Lesson scheduling failed (%s)", type(error).__name__)

    @app.get(ROUTE)
    def mine(uid: int = Depends(current_user)):
        with connect() as db:
            db.execute("BEGIN")
            return list_lessons(db, uid, enabled)

    @app.post(ROUTE + "/ensure")
    def ensure(body: Optional[Empty] = None, uid: int = Depends(current_user)):
        return prepare(uid)

    @app.post(ROUTE + "/{lesson_id}/start")
    def open_lesson(lesson_id: int, body: Optional[Empty] = None, uid: int = Depends(current_user)):
        return prepare(uid, opened=lesson_id)

    @app.post(ROUTE, status_code=202)
    def retry(body: Optional[Empty] = None, uid: int = Depends(current_user)):
        if not enabled:
            raise HTTPException(503, "Lesson generation is unavailable in this preview.")
        return prepare(uid, retry=True)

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
            result = lesson_tasks.check(task, payload.answer, ai_check=payload.ai_check)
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
        # Страховка для старой вкладки и для потерянного запроса /start.
        on_entry(uid)
        return {"correct": result["correct"], "feedback": result["feedback"],
                **answer_feedback.grammar_review(uid, task, payload.answer, result["correct"])}

    return on_entry
