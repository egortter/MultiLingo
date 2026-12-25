from __future__ import annotations

import os
import secrets
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field
from datetime import date

import jwt
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .db import get_connection, init_db
from .schemas import (
    ALLOWED_ACTIVITY_TYPES,
    AttemptCreate,
    GoalPatch,
    InterestsReplace,
    LoginRequest,
    ProfilePatch,
    UserRegister,
)
from .tester import Tester
from .security import (
    create_access_token,
    decode_access_token,
    hash_password,
    hash_login,
    hash_token,
    verify_password,
)

ACCESS_TOKEN_EXPIRE_DAYS = int(os.getenv("ACCESS_TOKEN_EXPIRE_DAYS", "7"))
if ACCESS_TOKEN_EXPIRE_DAYS < 1 or ACCESS_TOKEN_EXPIRE_DAYS > 90:
    raise RuntimeError("ACCESS_TOKEN_EXPIRE_DAYS must be between 1 and 90")

MASTERY_ALPHA = 0.4
REVIEW_INTERVALS_DAYS = (1, 3, 7, 14, 30)
PRIORITY_BY_STATUS = {"needs_review": 1, "learning": 2, "mastered": 3}

origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="English Learning API",
    description="Public API with account authentication and per-user learning data.",
    version="3.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

bearer_scheme = HTTPBearer(auto_error=False)


def _public_user(row: sqlite3.Row | dict) -> dict:
    data = dict(row)
    data.pop("password_hash", None)
    data.pop("login_hash", None)
    data.pop("_session_id", None)
    data.pop("session_id", None)
    data.pop("session_expires_at", None)
    return data


def _create_session(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=ACCESS_TOKEN_EXPIRE_DAYS)
    # Insert a unique temporary value to obtain the database session ID first.
    temporary_hash = "pending-" + secrets.token_hex(24)
    with get_connection() as connection:
        cursor = connection.execute(
            "INSERT INTO sessions (user_id, token_hash, expires_at) VALUES (?, ?, ?)",
            (user_id, temporary_hash, expires_at.isoformat()),
        )
        session_id = cursor.lastrowid
        token = create_access_token(user_id, session_id, expires_at)
        connection.execute(
            "UPDATE sessions SET token_hash = ? WHERE id = ?",
            (hash_token(token), session_id),
        )
    return token


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized

    token = credentials.credentials
    try:
        claims = decode_access_token(token)
        user_id = int(claims["sub"])
        session_id = int(claims["sid"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise unauthorized

    with get_connection() as connection:
        row = connection.execute(
            """SELECT users.*, sessions.id AS session_id, sessions.expires_at AS session_expires_at
               FROM sessions
               JOIN users ON users.id = sessions.user_id
               WHERE sessions.id = ? AND sessions.user_id = ?
                 AND sessions.token_hash = ? AND sessions.revoked_at IS NULL""",
            (session_id, user_id, hash_token(token)),
        ).fetchone()

    if row is None:
        raise unauthorized
    try:
        session_expiry = datetime.fromisoformat(row["session_expires_at"].replace("Z", "+00:00"))
        if session_expiry <= datetime.now(timezone.utc):
            raise unauthorized
    except (ValueError, AttributeError):
        raise unauthorized

    user = _public_user(row)
    user["_session_id"] = row["session_id"]
    return user


def _profile_update(user_id: int, payload: ProfilePatch) -> dict:
    updates = {
        key: value
        for key, value in payload.model_dump(exclude_unset=True).items()
        if value is not None
    }
    if not updates:
        raise HTTPException(status_code=400, detail="No profile fields were provided")
    updates["updated_at"] = datetime.now(timezone.utc).isoformat()
    assignments = ", ".join(f"{key} = ?" for key in updates)
    with get_connection() as connection:
        connection.execute(
            f"UPDATE users SET {assignments} WHERE id = ?",
            (*updates.values(), user_id),
        )
        row = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _public_user(row)


@app.get("/api/v1/health")
def health():
    try:
        with get_connection() as connection:
            connection.execute("SELECT 1")
        return {"status": "ok", "database": "connected"}
    except sqlite3.Error:
        raise HTTPException(
            status_code=503,
            detail="Database connection failed",
        )


# Authentication -----------------------------------------------------------

@app.post("/api/v1/auth/register", status_code=201)
def register(payload: UserRegister):
    fields = payload.model_dump()
    login = fields.pop("login")
    password = fields.pop("password")
    fields["password_hash"] = hash_password(password)
    fields["login_hash"] = hash_login(login)
    columns = ", ".join(fields.keys())
    placeholders = ", ".join("?" for _ in fields)
    try:
        with get_connection() as connection:
            cursor = connection.execute(
                f"INSERT INTO users ({columns}) VALUES ({placeholders})",
                tuple(fields.values()),
            )
            user_id = cursor.lastrowid
            row = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="This login is already taken") from exc

    token = _create_session(user_id)
    return {"access_token": token, "token_type": "bearer", "user": _public_user(row)}


@app.post("/api/v1/auth/login")
def login(payload: LoginRequest):
    with get_connection() as connection:
        row = connection.execute(
            "SELECT * FROM users WHERE login_hash = ?",
            (hash_login(payload.login),),
        ).fetchone()
    if row is None or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Incorrect login or password")

    token = _create_session(row["id"])
    return {"access_token": token, "token_type": "bearer", "user": _public_user(row)}


@app.post("/api/v1/auth/logout")
def logout(user: dict = Depends(get_current_user)):
    with get_connection() as connection:
        connection.execute(
            "UPDATE sessions SET revoked_at = ? WHERE id = ? AND user_id = ? AND revoked_at IS NULL",
            (datetime.now(timezone.utc).isoformat(), user["_session_id"], user["id"]),
        )
    return {"status": "logged_out"}


@app.get("/api/v1/auth/me")
def auth_me(user: dict = Depends(get_current_user)):
    return _public_user(user)


# Profile fields now live directly in users --------------------------------

@app.get("/api/v1/profile")
def get_profile(user: dict = Depends(get_current_user)):
    return _public_user(user)


@app.post("/api/v1/profile")
def create_or_update_profile(payload: ProfilePatch, user: dict = Depends(get_current_user)):
    # Kept for compatibility with a frontend that still sends POST /profile.
    return _profile_update(user["id"], payload)


@app.patch("/api/v1/profile")
def update_profile(payload: ProfilePatch, user: dict = Depends(get_current_user)):
    return _profile_update(user["id"], payload)


# Interests -----------------------------------------------------------------

@app.get("/api/v1/profile/interests")
def get_interests(user: dict = Depends(get_current_user)):
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT id, name, priority, created_at FROM interests "
            "WHERE user_id = ? ORDER BY priority DESC, name COLLATE NOCASE",
            (user["id"],),
        ).fetchall()
    return [dict(row) for row in rows]


@app.put("/api/v1/profile/interests")
def replace_interests(payload: InterestsReplace, user: dict = Depends(get_current_user)):
    normalized: dict[str, tuple[str, int]] = {}
    for item in payload.items:
        name = item.name.strip()
        if name:
            normalized[name.casefold()] = (name, item.priority)
    with get_connection() as connection:
        connection.execute("DELETE FROM interests WHERE user_id = ?", (user["id"],))
        for name, priority in normalized.values():
            connection.execute(
                "INSERT INTO interests (user_id, name, priority) VALUES (?, ?, ?)",
                (user["id"], name, priority),
            )
        rows = connection.execute(
            "SELECT id, name, priority, created_at FROM interests "
            "WHERE user_id = ? ORDER BY priority DESC, name COLLATE NOCASE",
            (user["id"],),
        ).fetchall()
    return [dict(row) for row in rows]


# Learning progress --------------------------------------------------------

def _next_review_iso(now: datetime, mastery: float, is_correct: bool) -> str:
    if not is_correct:
        days = REVIEW_INTERVALS_DAYS[0]
    elif mastery >= 80:
        days = REVIEW_INTERVALS_DAYS[-1]
    elif mastery >= 60:
        days = REVIEW_INTERVALS_DAYS[-2]
    elif mastery >= 40:
        days = REVIEW_INTERVALS_DAYS[-3]
    else:
        days = REVIEW_INTERVALS_DAYS[1]
    return (now + timedelta(days=days)).isoformat()


def _new_mastery(previous: float | None, is_correct: bool) -> float:
    target = 100.0 if is_correct else 0.0
    if previous is None:
        return target
    return round(previous * (1 - MASTERY_ALPHA) + target * MASTERY_ALPHA, 2)


def _status_for(mastery: float, attempts_count: int, is_correct: bool) -> str:
    if not is_correct:
        return "needs_review"
    if attempts_count >= 3 and mastery >= 80:
        return "mastered"
    return "learning"


def _update_grammar_progress(
    connection: sqlite3.Connection,
    user_id: int,
    topic_key: str,
    is_correct: bool,
    now: datetime,
) -> None:
    """Обновляет прогресс по грамматической теме после одного observation."""
    topic = topic_key.strip().lower()
    topic = topic.replace(" ", "_").strip("_")
    if not topic:
        return

    existing = connection.execute(
        "SELECT * FROM grammar_progress WHERE user_id = ? AND topic = ?",
        (user_id, topic),
    ).fetchone()

    if existing is None:
        total_attempts = 1
        correct_count = int(is_correct)
        wrong_count = int(not is_correct)
        consecutive_correct = 1 if is_correct else 0
    else:
        total_attempts = existing["total_attempts"] + 1
        correct_count = existing["correct_count"] + int(is_correct)
        wrong_count = existing["wrong_count"] + int(not is_correct)
        consecutive_correct = (
            existing["consecutive_correct"] + 1 if is_correct else 0
        )

    mastery_score = round(correct_count / total_attempts, 4)
    review_days = (
        1 if not is_correct else
        3 if consecutive_correct == 2 else
        7 if consecutive_correct == 3 else
        14 if consecutive_correct == 4 else
        30 if consecutive_correct >= 5 else
        1
    )
    last_practiced_at = now.isoformat()
    next_review_at = (now + timedelta(days=review_days)).isoformat()

    if existing is None:
        connection.execute(
            """
            INSERT INTO grammar_progress
                (user_id, topic, mastery_score, consecutive_correct,
                 total_attempts, correct_count, wrong_count,
                 last_practiced_at, next_review_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id, topic, mastery_score, consecutive_correct,
                total_attempts, correct_count, wrong_count,
                last_practiced_at, next_review_at,
            ),
        )
    else:
        connection.execute(
            """
            UPDATE grammar_progress
            SET mastery_score = ?, consecutive_correct = ?,
                total_attempts = ?, correct_count = ?, wrong_count = ?,
                last_practiced_at = ?, next_review_at = ?
            WHERE user_id = ? AND topic = ?
            """,
            (
                mastery_score, consecutive_correct, total_attempts,
                correct_count, wrong_count, last_practiced_at,
                next_review_at, user_id, topic,
            ),
        )


def _without_user_id(row: sqlite3.Row | dict) -> dict:
    data = dict(row)
    data.pop("user_id", None)
    return data


def _effective_streak(current: int, last_day_str: str | None, today: date) -> int:
    """Актуальный стрик с грейсом: если вчера занимался — стрик жив."""
    if not last_day_str:
        return 0
    last_day = datetime.strptime(last_day_str, "%Y-%m-%d").date()
    if last_day == today:
        return current
    if last_day == today - timedelta(days=1):
        return current
    return 0


def _update_streak(connection: sqlite3.Connection, user_id: int, today: date) -> None:
    """Инкрементально обновляет current_streak / best_streak при активности."""
    row = connection.execute(
        "SELECT current_streak, best_streak, last_active_day "
        "FROM user_streaks WHERE user_id = ?",
        (user_id,),
    ).fetchone()

    if row is None:
        connection.execute(
            "INSERT INTO user_streaks (user_id, current_streak, best_streak, last_active_day) "
            "VALUES (?, 1, 1, ?)",
            (user_id, today.isoformat()),
        )
        return

    last_day_str = row["last_active_day"]
    if last_day_str == today.isoformat():
        return  # уже занимался сегодня — ничего не меняем

    current = row["current_streak"]
    best = row["best_streak"]
    last_day = datetime.strptime(last_day_str, "%Y-%m-%d").date() if last_day_str else None

    if last_day is not None and last_day == today - timedelta(days=1):
        current += 1
    else:
        current = 1

    best = max(best, current)

    connection.execute(
        "UPDATE user_streaks SET current_streak = ?, best_streak = ?, "
        "last_active_day = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') "
        "WHERE user_id = ?",
        (current, best, today.isoformat(), user_id),
    )


def _activity_breakdown(connection: sqlite3.Connection, user_id: int) -> dict:
    rows = connection.execute(
        """
        SELECT activity_type,
               SUM(attempts_count) AS count,
               SUM(total_seconds) AS total_seconds,
               CASE WHEN SUM(score_max_count) > 0
                    THEN SUM(score_sum) / SUM(score_max_count)
                    ELSE NULL END AS avg_score_pct
        FROM daily_stats
        WHERE user_id = ?
        GROUP BY activity_type
        ORDER BY count DESC
        """,
        (user_id,),
    ).fetchall()
    return {
        row["activity_type"]: {
            "count": row["count"],
            "total_seconds": row["total_seconds"],
            "avg_score_percent": round(row["avg_score_pct"], 2) if row["avg_score_pct"] is not None else None,
        }
        for row in rows
    }


def _achievements(ctx: dict) -> list[dict]:
    """ctx — уже посчитанные агрегаты из /stats."""
    out = []

    def add(code, title, description, unlocked, current=0, target=1):
        out.append({
            "code": code,
            "title": title,
            "description": description,
            "unlocked": bool(unlocked),
            "progress": {"current": min(current, target), "target": target},
        })

    total_seconds = ctx["total_seconds"]
    attempts_total = ctx["attempts_total"]
    best_streak = ctx["best_streak"]
    activities = ctx["activities"]
    perfect_count = ctx["perfect_count"]
    zero_correct_count = ctx["zero_correct_count"]

    # время
    add("first_attempt", "Первый шаг", "Выполни первое упражнение",
        attempts_total >= 1, attempts_total, 1)
    add("time_1h", "Час за учёбой", "Позанимайся суммарно 1 час",
        total_seconds >= 3600, total_seconds, 3600)
    add("time_10h", "10 часов", "Позанимайся суммарно 10 часов",
        total_seconds >= 36000, total_seconds, 36000)
    add("time_100h", "100 часов", "Позанимайся суммарно 100 часов",
        total_seconds >= 360000, total_seconds, 360000)
    add("attempts_100", "Сотня", "Выполни 100 упражнений",
        attempts_total >= 100, attempts_total, 100)
    add("attempts_1000", "Тысяча", "Выполни 1000 упражнений",
        attempts_total >= 1000, attempts_total, 1000)

    # стрики
    add("streak_3", "Три дня подряд", "Занимайся 3 дня подряд",
        best_streak >= 3, best_streak, 3)
    add("streak_7", "Неделя", "Занимайся 7 дней подряд",
        best_streak >= 7, best_streak, 7)
    add("streak_30", "Месяц", "Занимайся 30 дней подряд",
        best_streak >= 30, best_streak, 30)
    add("streak_100", "Сто дней", "Занимайся 100 дней подряд",
        best_streak >= 100, best_streak, 100)

    # активности
    speaking = activities.get("speaking", {}).get("count", 0)
    vocab = activities.get("vocabulary", {}).get("count", 0)
    snake = activities.get("minigame_snake", {}).get("count", 0)
    wb = activities.get("minigame_wordblast", {}).get("count", 0)
    add("speaker_1", "Первый спикинг", "Пройди первый speaking-тест",
        speaking >= 1, speaking, 1)
    add("speaker_10", "10 спикингов", "Пройди 10 speaking-тестов",
        speaking >= 10, speaking, 10)
    add("speaker_50", "50 спикингов", "Пройди 50 speaking-тестов",
        speaking >= 50, speaking, 50)
    add("vocab_50", "50 словарных", "Выполни 50 словарных упражнений",
        vocab >= 50, vocab, 50)
    add("wordblast_first", "WordBlast", "Попробуйте WordBlast", wb >= 1, wb, 1)
    add("snake_first", "Snake", "Попробуйте Snake", snake >= 1, snake, 1)

    # качество
    add("perfect_attempt", "Идеально", "Получи 100% в одном упражнении",
        perfect_count >= 1, perfect_count, 1)
    add("perfect_10", "10 идеальных", "Получи 100% в 10 упражнениях",
        perfect_count >= 10, perfect_count, 10)
    add("totally_wrong", "0% правильных",
        "Чтобы дать исключительно неверные ответы, нужно знать правильные", zero_correct_count >= 1, zero_correct_count, 1)
    

    # правильные / неправильные ответы
    correct_total = ctx["correct_total"]
    wrong_total = ctx["wrong_total"]
    add("correct_100", "100 правильных", "Дай 100 правильных ответов",
        correct_total >= 100, correct_total, 100)
    add("correct_1000", "1000 правильных", "Дай 1000 правильных ответов",
        correct_total >= 1000, correct_total, 1000)
    add("wrong_100", "Учимся на ошибках", "Сделай 100 ошибок — не бойся ошибаться",
        wrong_total >= 100, wrong_total, 100)

    # время суток (UTC)
    early_count = ctx["early_count"]
    night_count = ctx["night_count"]
    weekend_count = ctx["weekend_count"]
    add("early_bird", "Ранняя пташка", "Позанимайся до 07:00 UTC",
        early_count >= 1, early_count, 1)
    add("night_owl", "Полуночник", "Позанимайся после 23:00 UTC",
        night_count >= 1, night_count, 1)
    add("weekend_warrior", "Выходной воин", "Позанимайся в субботу или воскресенье",
        weekend_count >= 1, weekend_count, 1)

    # разнообразие
    all_types_count = len(activities)
    add("all_rounder", "Мастер на все руки", "Попробуй 4 разных типа активности",
        all_types_count >= 4, all_types_count, 4)
    add("all_types_day", "How did we get here?",
        "Попробуй все типы активности за один день",
        ctx["max_types_in_day"] >= len(ALLOWED_ACTIVITY_TYPES),
        ctx["max_types_in_day"], len(ALLOWED_ACTIVITY_TYPES))

    # профиль
    add("profile_complete", "Полный профиль",
        "Заполни родной язык, цель обучения и частоту занятий",
        ctx["profile_complete"])

    return out

@app.post("/api/v1/attempts", status_code=201)
def create_attempt(payload: AttemptCreate, user: dict = Depends(get_current_user)):
    now = datetime.now(timezone.utc)
    with get_connection() as connection:
        cursor = connection.execute(
            """INSERT INTO attempts
               (user_id, activity_type, score, max_score, duration_seconds)
               VALUES (?, ?, ?, ?, ?)""",
            (user["id"], payload.activity_type, payload.score, payload.max_score, payload.duration_seconds),
        )
        attempt_id = cursor.lastrowid

        for observation in payload.observations:
            key = observation.key.strip()
            display = observation.display.strip()
            connection.execute(
                """INSERT INTO observations
                   (user_id, attempt_id, item_type, item_key, display, is_correct)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (user["id"], attempt_id, observation.item_type, key, display, int(observation.is_correct)),
            )

            existing = connection.execute(
                "SELECT * FROM goals WHERE user_id = ? AND item_type = ? AND item_key = ?",
                (user["id"], observation.item_type, key),
            ).fetchone()

            if existing is None:
                attempts_count = 1
                correct_count = int(observation.is_correct)
                wrong_count = int(not observation.is_correct)
                mastery = _new_mastery(None, observation.is_correct)
            else:
                attempts_count = existing["attempts_count"] + 1
                correct_count = existing["correct_count"] + int(observation.is_correct)
                wrong_count = existing["wrong_count"] + int(not observation.is_correct)
                mastery = _new_mastery(existing["mastery_score"], observation.is_correct)

            status_value = _status_for(mastery, attempts_count, observation.is_correct)
            priority = PRIORITY_BY_STATUS[status_value]
            next_review = _next_review_iso(now, mastery, observation.is_correct)

            if existing is None:
                connection.execute(
                    """INSERT INTO goals
                       (user_id, item_type, item_key, display, mastery_score, attempts_count,
                        correct_count, wrong_count, priority, status, next_review_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (user["id"], observation.item_type, key, display, mastery, attempts_count,
                     correct_count, wrong_count, priority, status_value, next_review),
                )
            else:
                connection.execute(
                    """UPDATE goals
                       SET display = ?, mastery_score = ?, attempts_count = ?,
                           correct_count = ?, wrong_count = ?, priority = ?,
                           status = ?, next_review_at = ?,
                           updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                       WHERE id = ? AND user_id = ?""",
                    (display, mastery, attempts_count, correct_count, wrong_count,
                     priority, status_value, next_review, existing["id"], user["id"]),
                )

            if observation.item_type == "grammar":
                _update_grammar_progress(
                    connection, user["id"], key, observation.is_correct, now
                )

        attempt = connection.execute(
            "SELECT * FROM attempts WHERE id = ? AND user_id = ?", (attempt_id, user["id"])
        ).fetchone()
        observations = connection.execute(
            "SELECT * FROM observations WHERE attempt_id = ? AND user_id = ? ORDER BY id",
            (attempt_id, user["id"]),
        ).fetchall()


        # daily_stats upsert (с разбивкой по activity_type)
        day = now.strftime("%Y-%m-%d")
        score_pct = None
        if payload.score is not None and payload.max_score is not None and payload.max_score > 0:
            score_pct = payload.score * 100.0 / payload.max_score

        connection.execute(
            """
            INSERT INTO daily_stats
                (user_id, day, activity_type, total_seconds, attempts_count, score_sum, score_max_count)
            VALUES (?, ?, ?, ?, 1, ?, ?)
            ON CONFLICT(user_id, day, activity_type) DO UPDATE SET
                total_seconds = total_seconds + excluded.total_seconds,
                attempts_count = attempts_count + 1,
                score_sum = score_sum + excluded.score_sum,
                score_max_count = score_max_count + excluded.score_max_count,
                updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
            """,
            (
                user["id"], day, payload.activity_type,
                payload.duration_seconds,
                score_pct if score_pct is not None else 0.0,
                1 if score_pct is not None else 0,
            ),
        )

        # streak (общий, не по типам)
        _update_streak(connection, user["id"], now.date())

    result = _without_user_id(attempt)
    result["observations"] = [_without_user_id(row) for row in observations]
    return result


@app.get("/api/v1/attempts")
def list_attempts(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(get_current_user),
):
    with get_connection() as connection:
        rows = connection.execute(
            """SELECT * FROM attempts WHERE user_id = ?
               ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?""",
            (user["id"], limit, offset),
        ).fetchall()
    return [_without_user_id(row) for row in rows]


@app.get("/api/v1/attempts/{attempt_id}")
def get_attempt(attempt_id: int, user: dict = Depends(get_current_user)):
    with get_connection() as connection:
        attempt = connection.execute(
            "SELECT * FROM attempts WHERE id = ? AND user_id = ?", (attempt_id, user["id"])
        ).fetchone()
        if attempt is None:
            raise HTTPException(status_code=404, detail="Attempt not found")
        observations = connection.execute(
            "SELECT * FROM observations WHERE attempt_id = ? AND user_id = ? ORDER BY id",
            (attempt_id, user["id"]),
        ).fetchall()
    result = _without_user_id(attempt)
    result["observations"] = [_without_user_id(row) for row in observations]
    return result


@app.get("/api/v1/goals")
def list_goals(
    status_filter: Literal["learning", "needs_review", "mastered"] | None = Query(default=None, alias="status"),
    item_type: Literal["word", "topic", "grammar", "phrase"] | None = None,
    due_only: bool = False,
    limit: int = Query(default=100, ge=1, le=500),
    user: dict = Depends(get_current_user),
):
    conditions = ["user_id = ?"]
    params: list = [user["id"]]
    if status_filter:
        conditions.append("status = ?")
        params.append(status_filter)
    if item_type:
        conditions.append("item_type = ?")
        params.append(item_type)
    if due_only:
        conditions.append("(next_review_at IS NULL OR next_review_at <= ?)")
        params.append(datetime.now(timezone.utc).isoformat())
    where = "WHERE " + " AND ".join(conditions)
    params.append(limit)
    with get_connection() as connection:
        rows = connection.execute(
            f"SELECT * FROM goals {where} ORDER BY priority ASC, next_review_at ASC LIMIT ?",
            tuple(params),
        ).fetchall()
    return [_without_user_id(row) for row in rows]


@app.patch("/api/v1/goals/{goal_id}")
def update_goal(goal_id: int, payload: GoalPatch, user: dict = Depends(get_current_user)):
    updates = {
        key: value
        for key, value in payload.model_dump(exclude_unset=True).items()
        if value is not None
    }
    if not updates:
        raise HTTPException(status_code=400, detail="No goal fields were provided")
    if "next_review_at" in updates and isinstance(updates["next_review_at"], datetime):
        updates["next_review_at"] = updates["next_review_at"].isoformat()
    updates["updated_at"] = datetime.now(timezone.utc).isoformat()
    assignments = ", ".join(f"{key} = ?" for key in updates)
    with get_connection() as connection:
        cursor = connection.execute(
            f"UPDATE goals SET {assignments} WHERE id = ? AND user_id = ?",
            (*updates.values(), goal_id, user["id"]),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Goal not found")
        row = connection.execute(
            "SELECT * FROM goals WHERE id = ? AND user_id = ?", (goal_id, user["id"])
        ).fetchone()
    return _without_user_id(row)


@app.get("/api/v1/dashboard")
def dashboard(user: dict = Depends(get_current_user)):
    with get_connection() as connection:
        total_attempts = connection.execute(
            "SELECT COUNT(*) AS count FROM attempts WHERE user_id = ?", (user["id"],)
        ).fetchone()["count"]
        average_score = connection.execute(
            """SELECT AVG(score * 100.0 / max_score) AS average
               FROM attempts
               WHERE user_id = ? AND score IS NOT NULL AND max_score IS NOT NULL AND max_score > 0""",
            (user["id"],),
        ).fetchone()["average"]
        goal_counts = connection.execute(
            "SELECT status, COUNT(*) AS count FROM goals WHERE user_id = ? GROUP BY status",
            (user["id"],),
        ).fetchall()
        due_items = connection.execute(
            """SELECT COUNT(*) AS count FROM goals
               WHERE user_id = ? AND (next_review_at IS NULL OR next_review_at <= ?)""",
            (user["id"], datetime.now(timezone.utc).isoformat()),
        ).fetchone()["count"]
    return {
        "profile": _public_user(user),
        "total_attempts": total_attempts,
        "average_score_percent": round(average_score, 2) if average_score is not None else None,
        "goals": {row["status"]: row["count"] for row in goal_counts},
        "due_items": due_items,
    }


@app.get("/api/v1/stats")
def stats(user: dict = Depends(get_current_user)):
    now = datetime.now(timezone.utc)
    today = now.date()
    week_ago = today - timedelta(days=6)
    month_ago = today - timedelta(days=29)

    with get_connection() as connection:
        total_seconds = connection.execute(
            "SELECT COALESCE(SUM(total_seconds), 0) AS s FROM daily_stats WHERE user_id = ?",
            (user["id"],),
        ).fetchone()["s"]
        week_seconds = connection.execute(
            "SELECT COALESCE(SUM(total_seconds), 0) AS s FROM daily_stats "
            "WHERE user_id = ? AND day >= ?",
            (user["id"], week_ago.isoformat()),
        ).fetchone()["s"]
        month_seconds = connection.execute(
            "SELECT COALESCE(SUM(total_seconds), 0) AS s FROM daily_stats "
            "WHERE user_id = ? AND day >= ?",
            (user["id"], month_ago.isoformat()),
        ).fetchone()["s"]

        streak_row = connection.execute(
            "SELECT current_streak, best_streak, last_active_day "
            "FROM user_streaks WHERE user_id = ?",
            (user["id"],),
        ).fetchone()
        if streak_row is None:
            current_streak = 0
            best_streak = 0
        else:
            current_streak = _effective_streak(
                streak_row["current_streak"], streak_row["last_active_day"], today
            )
            best_streak = streak_row["best_streak"]

        last_activity = connection.execute(
            "SELECT MAX(created_at) AS last FROM attempts WHERE user_id = ?",
            (user["id"],),
        ).fetchone()["last"]

        activities = _activity_breakdown(connection, user["id"])

        attempts_total = connection.execute(
            "SELECT COUNT(*) AS c FROM attempts WHERE user_id = ?", (user["id"],)
        ).fetchone()["c"]
        perfect_count = connection.execute(
            "SELECT COUNT(*) AS c FROM attempts "
            "WHERE user_id = ? AND max_score > 0 AND score IS NOT NULL AND score = max_score",
            (user["id"],),
        ).fetchone()["c"]
        mastered_total = connection.execute(
            "SELECT COUNT(*) AS c FROM goals WHERE user_id = ? AND status = 'mastered'",
            (user["id"],),
        ).fetchone()["c"]
        mastered_rows = connection.execute(
            "SELECT item_type, COUNT(*) AS c FROM goals "
            "WHERE user_id = ? AND status = 'mastered' GROUP BY item_type",
            (user["id"],),
        ).fetchall()
        mastered_by_type = {r["item_type"]: r["c"] for r in mastered_rows}

        avg_acc = connection.execute(
            "SELECT AVG(score * 100.0 / max_score) AS a FROM attempts "
            "WHERE user_id = ? AND score IS NOT NULL AND max_score > 0",
            (user["id"],),
        ).fetchone()["a"] or 0.0

        zero_correct_count = connection.execute(
            """
            SELECT COUNT(*) AS c FROM attempts a
            WHERE a.user_id = ?
              AND (
                (a.score IS NOT NULL AND a.score = 0)
                OR (
                  EXISTS (SELECT 1 FROM observations o WHERE o.attempt_id = a.id AND o.user_id = a.user_id)
                  AND NOT EXISTS (
                    SELECT 1 FROM observations o
                    WHERE o.attempt_id = a.id AND o.user_id = a.user_id AND o.is_correct = 1
                  )
                )
              )
            """,
            (user["id"],),
        ).fetchone()["c"]

        obs_row = connection.execute(
            "SELECT "
            "COALESCE(SUM(is_correct), 0) AS correct_total, "
            "COALESCE(SUM(1 - is_correct), 0) AS wrong_total "
            "FROM observations WHERE user_id = ?",
            (user["id"],),
        ).fetchone()

        time_row = connection.execute(
            "SELECT "
            "COALESCE(SUM(CASE WHEN CAST(strftime('%H', created_at) AS INTEGER) < 7 THEN 1 ELSE 0 END), 0) AS early_count, "
            "COALESCE(SUM(CASE WHEN CAST(strftime('%H', created_at) AS INTEGER) >= 23 THEN 1 ELSE 0 END), 0) AS night_count, "
            "COALESCE(SUM(CASE WHEN strftime('%w', created_at) IN ('0','6') THEN 1 ELSE 0 END), 0) AS weekend_count "
            "FROM attempts WHERE user_id = ?",
            (user["id"],),
        ).fetchone()

        day_types_row = connection.execute(
            "SELECT COALESCE(MAX(types), 0) AS max_types FROM ("
            "  SELECT day, COUNT(DISTINCT activity_type) AS types "
            "  FROM daily_stats WHERE user_id = ? GROUP BY day"
            ")",
            (user["id"],),
        ).fetchone()

        profile = connection.execute(
            "SELECT native_language, learning_goal, study_frequency "
            "FROM users WHERE id = ?",
            (user["id"],),
        ).fetchone()
        profile_complete = bool(
            profile
            and profile["native_language"].strip()
            and profile["learning_goal"].strip()
            and profile["study_frequency"].strip()
        )

        ctx = {
            "total_seconds": total_seconds,
            "attempts_total": attempts_total,
            "best_streak": best_streak,
            "activities": activities,
            "avg_accuracy": avg_acc,
            "mastered_total": mastered_total,
            "mastered_by_type": mastered_by_type,
            "perfect_count": perfect_count,
            "zero_correct_count": zero_correct_count,
            "correct_total": obs_row["correct_total"],
            "wrong_total": obs_row["wrong_total"],
            "early_count": time_row["early_count"],
            "night_count": time_row["night_count"],
            "weekend_count": time_row["weekend_count"],
            "max_types_in_day": day_types_row["max_types"],
            "profile_complete": profile_complete,
        }
        achievements = _achievements(ctx)

    return {
        "total_seconds": total_seconds,
        "week_seconds": week_seconds,
        "month_seconds": month_seconds,
        "current_streak_days": current_streak,
        "best_streak_days": best_streak,
        "last_activity_at": last_activity,
        "activities": activities,
        "achievements": achievements,
    }


@app.get("/api/v1/stats/daily")
def stats_daily(days: int = Query(default=30, ge=1, le=365), user: dict = Depends(get_current_user)):
    since = (datetime.now(timezone.utc).date() - timedelta(days=days - 1)).isoformat()
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT day, activity_type, total_seconds, attempts_count, score_sum, score_max_count
            FROM daily_stats
            WHERE user_id = ? AND day >= ?
            ORDER BY day ASC, activity_type ASC
            """,
            (user["id"], since),
        ).fetchall()
    return [dict(row) for row in rows]


# Server-side exercise definitions -----------------------------------------
#
# The browser must NOT send correct_answer / correct_digits / correct_pairs.
# Store the answer key on the server. For now this registry is an in-code
# placeholder because the current SQLite schema does not contain a tasks table.
# Replace these examples with your real tasks, or later load them from a
# dedicated tasks/content table.
#
# Supported task config examples (uncomment and adapt):
# CHECK_TASKS = {
#     101: {
#         "kind": "exact",
#         "task_subtype": "vocabulary",
#         "correct_answer": "apple",
#         "item_type": "word",
#         "item_key": "word:apple",
#         "display": "apple",
#     },
#     102: {
#         "kind": "essay",
#         "task_subtype": "writing",
#         "task_prompt": "Write a short paragraph about your hobby.",
#         "item_type": "topic",
#         "item_key": "topic:my-hobby",
#         "display": "My hobby",
#         "correct_threshold": 70,
#     },
#     103: {
#         "kind": "digits",
#         "task_subtype": "listening",
#         "correct_digits": "48291",
#         "item_type": "phrase",
#         "item_key": "listening:number-sequence-1",
#         "display": "Number sequence",
#     },
#     104: {
#         "kind": "pairs",
#         "task_subtype": "vocabulary",
#         "correct_pairs": [["apple", "яблоко"], ["book", "книга"]],
#         "item_type": "word",
#         "item_key": "matching:basic-fruit-and-objects",
#         "display": "Match the words",
#     },
# }
CHECK_TASKS: dict[int, dict[str, Any]] = {}


class _CheckRequestBase(BaseModel):
    duration_seconds: int = Field(default=0, ge=0, le=86_400)


class ExactAnswerCheckRequest(_CheckRequestBase):
    user_answer: str = Field(default="", max_length=10_000)


class EssayCheckRequest(_CheckRequestBase):
    user_answer: str = Field(min_length=1, max_length=20_000)


class ListeningCheckRequest(_CheckRequestBase):
    user_digits: str = Field(default="", max_length=2_000)


class PairCheckRequest(_CheckRequestBase):
    user_pairs: list[tuple[str, str]] = Field(max_length=500)


def _get_check_task(task_id: int, expected_kind: str) -> dict[str, Any]:
    task = CHECK_TASKS.get(task_id)
    if task is None:
        raise HTTPException(
            status_code=404,
            detail=f"Task {task_id} is not configured on the server",
        )
    if task.get("kind") != expected_kind:
        raise HTTPException(
            status_code=409,
            detail="This task is not configured for the requested check type",
        )
    return task


def _execute_tester_check(
    user: dict,
    check_callable: Callable[[Tester], dict[str, Any]],
) -> dict[str, Any]:
    """Run Tester and save its attempt using the existing DB/API logic.

    This calls create_attempt directly instead of making an HTTP request back
    into the same FastAPI server. The authenticated user comes only from JWT.
    """
    saved: dict[str, Any] = {}

    def save_attempt(payload: dict[str, Any]) -> dict[str, Any]:
        api_payload = {key: value for key, value in payload.items() if key != "_meta"}
        validated_payload = AttemptCreate.model_validate(api_payload)
        saved["attempt"] = create_attempt(validated_payload, user)
        return saved["attempt"]

    tester = Tester(db_save_callback=save_attempt)
    try:
        check_result = check_callable(tester)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if "attempt" not in saved:
        raise HTTPException(
            status_code=500,
            detail="The checker did not produce a saved attempt",
        )

    observations = check_result.get("observations", [])
    is_correct = bool(observations) and all(
        observation.get("is_correct") is True for observation in observations
    )

    return {
        "check": {
            "activity_type": check_result["activity_type"],
            "score": check_result["score"],
            "max_score": check_result["max_score"],
            "duration_seconds": check_result["duration_seconds"],
            "is_correct": is_correct,
            "feedback": check_result.get("_meta", {}),
        },
        "attempt": saved["attempt"],
    }


@app.post("/api/v1/check/exact/{task_id}", status_code=201)
def check_exact_answer(
    task_id: int,
    payload: ExactAnswerCheckRequest,
    user: dict = Depends(get_current_user),
):
    """Check a short text answer; expected answer comes from CHECK_TASKS."""
    task = _get_check_task(task_id, "exact")
    required = ("task_subtype", "correct_answer")
    if any(key not in task for key in required):
        raise HTTPException(status_code=500, detail="Exact task configuration is incomplete")

    return _execute_tester_check(
        user,
        lambda tester: tester.check_exact_string(
            task_id=task_id,
            task_subtype=task["task_subtype"],
            user_answer=payload.user_answer,
            correct_answer=task["correct_answer"],
            item_type=task.get("item_type", "word"),
            item_key=task.get("item_key"),
            display=task.get("display"),
            duration_seconds=payload.duration_seconds,
        ),
    )


@app.post("/api/v1/check/essay/{task_id}", status_code=201)
def check_essay_answer(
    task_id: int,
    payload: EssayCheckRequest,
    user: dict = Depends(get_current_user),
):
    """AI-check a writing/speaking answer using a server-side prompt."""
    task = _get_check_task(task_id, "essay")
    required = ("task_subtype", "task_prompt")
    if any(key not in task for key in required):
        raise HTTPException(status_code=500, detail="Essay task configuration is incomplete")

    return _execute_tester_check(
        user,
        lambda tester: tester.check_essay_or_speaking(
            task_id=task_id,
            task_subtype=task["task_subtype"],
            user_answer=payload.user_answer,
            task_prompt=task["task_prompt"],
            item_type=task.get("item_type", "topic"),
            item_key=task.get("item_key"),
            display=task.get("display"),
            duration_seconds=payload.duration_seconds,
            correct_threshold=task.get("correct_threshold", 70),
        ),
    )


@app.post("/api/v1/check/listening/{task_id}", status_code=201)
def check_listening_answer(
    task_id: int,
    payload: ListeningCheckRequest,
    user: dict = Depends(get_current_user),
):
    """Check a listened sequence; expected digits come from the server."""
    task = _get_check_task(task_id, "digits")
    required = ("task_subtype", "correct_digits")
    if any(key not in task for key in required):
        raise HTTPException(status_code=500, detail="Listening task configuration is incomplete")

    return _execute_tester_check(
        user,
        lambda tester: tester.check_digit_positions(
            task_id=task_id,
            task_subtype=task["task_subtype"],
            user_digits=payload.user_digits,
            correct_digits=task["correct_digits"],
            item_type=task.get("item_type", "phrase"),
            item_key=task.get("item_key"),
            display=task.get("display"),
            duration_seconds=payload.duration_seconds,
        ),
    )


@app.post("/api/v1/check/pairs/{task_id}", status_code=201)
def check_pair_answers(
    task_id: int,
    payload: PairCheckRequest,
    user: dict = Depends(get_current_user),
):
    """Check matching pairs; the expected pairs come from the server."""
    task = _get_check_task(task_id, "pairs")
    required = ("task_subtype", "correct_pairs")
    if any(key not in task for key in required):
        raise HTTPException(status_code=500, detail="Pairs task configuration is incomplete")

    return _execute_tester_check(
        user,
        lambda tester: tester.check_pairs(
            task_id=task_id,
            task_subtype=task["task_subtype"],
            user_pairs=payload.user_pairs,
            correct_pairs=task["correct_pairs"],
            item_type=task.get("item_type", "word"),
            item_key=task.get("item_key"),
            display=task.get("display"),
            duration_seconds=payload.duration_seconds,
        ),
    )


