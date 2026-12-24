"""Формы MultiLingo с отдельной проверенной копией API аккаунтов."""
from collections import deque
from datetime import date
from hashlib import sha256
import hmac
import importlib
import logging
import os
from pathlib import Path
import sys
import time
from threading import Lock

from fastapi import Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict, Field

from account_data import AccountData, initialize_practice
from parts import personal_lessons, word_store

COOKIE = "multilingo_session"
logger = logging.getLogger(__name__)


def load_backend():
    # web_demo/app.py уже называется app. Загружаем соседний пакет как backend.app.
    root = Path(os.environ["MULTILINGO_BACKEND_DIR"]).resolve(strict=True)
    if root.name != "backend" or not (root / "app/main.py").is_file():
        raise RuntimeError("Нужен каталог backend с app/main.py")
    path = Path(os.environ.get("ENGLISH_APP_DB_PATH") or os.environ["MULTILINGO_DB_PATH"])
    previous = os.environ.get("MULTILINGO_DB_PATH")
    if previous and Path(previous) != path:
        raise RuntimeError("Указаны два разных файла SQLite")
    if not path.is_absolute():
        raise RuntimeError("Задайте абсолютный ENGLISH_APP_DB_PATH")
    os.environ["ENGLISH_APP_DB_PATH"] = str(path)
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    if len(os.environ.get("JWT_SECRET_KEY", "")) < 32:
        raise RuntimeError("Не задан ключ входа")
    sys.path.insert(0, str(root.parent))
    try:
        backend = importlib.import_module("backend.app.main")
        backend_db = importlib.import_module("backend.app.db")
    finally:
        sys.path.pop(0)
    if Path(backend.__file__).resolve() != root / "app/main.py" or backend_db.DB_PATH != path:
        raise RuntimeError("Проверьте путь к backend и SQLite")
    return backend


def seed_statistics(backend):
    """Переносим историю только в пустые витрины. Новые записи делает create_attempt."""
    with backend.get_connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM daily_stats LIMIT 1").fetchone() or db.execute(
            "SELECT 1 FROM user_streaks LIMIT 1"
        ).fetchone():
            return
        db.execute("""
            INSERT INTO daily_stats
                (user_id, day, activity_type, total_seconds, attempts_count, score_sum, score_max_count)
            SELECT user_id, date(created_at), activity_type, SUM(duration_seconds), COUNT(*),
                   SUM(CASE WHEN score IS NOT NULL AND max_score > 0
                            THEN score * 100.0 / max_score ELSE 0 END),
                   COUNT(CASE WHEN score IS NOT NULL AND max_score > 0 THEN 1 END)
            FROM attempts GROUP BY user_id, date(created_at), activity_type
        """)
        for user_id, day in db.execute(
            "SELECT DISTINCT user_id, day FROM daily_stats ORDER BY user_id, day"
        ):
            backend._update_streak(db, user_id, date.fromisoformat(day))


def initialize(backend):
    backend.init_db()
    with backend.get_connection() as db:
        fields = {row[1] for row in db.execute("PRAGMA table_info(users)")}
        if not {"login_hash", "password_hash"} <= fields or {"email", "login"} & fields:
            raise RuntimeError("Ожидается схема users Тимофея с login_hash без login и email")
        word_store.initialize(db)
        initialize_practice(db)
        db.execute("""
            CREATE TABLE IF NOT EXISTS user_avatars (
                user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                avatar TEXT NOT NULL
            )""")
    if "login" not in backend.UserRegister.model_fields or "login" not in backend.LoginRequest.model_fields:
        raise RuntimeError("API должен принимать login при регистрации и входе")
    seed_statistics(backend)
    return AccountData(backend)


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid")
    login: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


def configured_accounts(app, guest_user, guest_data):
    if os.environ.get("MULTILINGO_ACCOUNT_MODE") != "1":
        return guest_user, guest_data
    key = os.environ.get("MULTILINGO_LOGIN_KEY", "")
    if len(key) < 32 or key == os.environ.get("JWT_SECRET_KEY"):
        raise RuntimeError("Задайте отдельный ключ псевдонимов")
    backend = load_backend()
    data = initialize(backend)
    loopback = os.environ.get("MULTILINGO_LOOPBACK_TEST") == "1"
    recent = deque()
    lock = Lock()

    @app.middleware("http")
    async def protect(request: Request, call_next):
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            expected = "https://" + (os.environ.get("PUBLIC_HOST") or request.url.netloc)
            if loopback:
                expected = "http://localhost:18761"
            if (request.headers.get("sec-fetch-site", "same-origin") not in {"same-origin", "none"}
                    or (origin and origin != expected)):
                return JSONResponse({"detail": "Открой сайт напрямую."}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
        return response

    def current(request: Request):
        token = request.cookies.get(COOKIE)
        if not token:
            raise HTTPException(401, "Войди в аккаунт.")
        return backend.get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token))

    def current_user(user: dict = Depends(current)):
        return user["id"]

    prepare_lesson = personal_lessons.install(app, current_user, backend, data.get_profile)
    data.on_profile_saved = prepare_lesson

    # Используем ту же сессию, что и у курса. user_id из запроса не принимаем.
    @app.get("/api/v1/stats")
    def statistics(user_id: int = Depends(current_user)):
        result = backend.stats(user={"id": user_id})
        labels = {
            "listening": "Listening", "speaking": "Speaking", "reading": "Reading",
            "writing": "Writing", "grammar": "Grammar", "vocabulary": "Vocabulary",
            "flashcards": "Flashcards", "minigame_snake": "Snake", "minigame_wordblast": "Word Blast",
        }
        if "other" in result["activities"]:
            labels["other"] = "Other"
        return {**result, "activity_labels": labels}

    @app.get("/api/v1/stats/daily")
    def daily(days: int = Query(30, ge=1, le=365), user_id: int = Depends(current_user)):
        return backend.stats_daily(days=days, user={"id": user_id})

    async def read_form(request: Request):
        # Валидатор FastAPI по умолчанию может повторить введённый пароль в ошибке.
        if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
            raise HTTPException(415, "Ожидается JSON.")
        try:
            form = Form.model_validate_json(await request.body())
        except ValueError:
            raise HTTPException(422, "Проверь логин и пароль.") from None
        name = form.login.strip().casefold()
        if not name or "@" in name:
            raise HTTPException(422, "Введи псевдоним без адреса почты.")
        # API сохраняет поле login. Передаём ему только HMAC псевдонима.
        digest = hmac.new(key.encode(), name.encode(), sha256).hexdigest()
        now = time.monotonic()
        with lock:
            while recent and recent[0][0] <= now - 60:
                recent.popleft()
            if len(recent) >= 60 or sum(k == digest for _, k in recent) >= 10:
                raise HTTPException(429, "Попробуй через минуту.")
            recent.append((now, digest))
        return {"login": digest, "password": form.password}

    def authenticate(payload, response, register):
        if register and len(payload["password"]) < 10:
            raise HTTPException(422, "Нужно не менее 10 символов.")
        try:
            if register:
                result = backend.register(backend.UserRegister(**payload))
            else:
                result = backend.login(backend.LoginRequest(**payload))
        except HTTPException as error:
            raise HTTPException(error.status_code, "Не удалось войти.") from None
        except Exception as error:
            # Не записываем пароль, адрес, тело ответа или токен.
            logger.error("Ошибка API входа: %s", type(error).__name__)
            raise HTTPException(503, "Не удалось открыть сеанс.") from None
        response.set_cookie(COOKIE, result["access_token"], secure=True, httponly=True,
                            samesite="strict", path="/", max_age=backend.ACCESS_TOKEN_EXPIRE_DAYS * 86400)
        if not register:
            prepare_lesson(result["user"]["id"])
        return {"authenticated": True}

    @app.post("/api/auth/register", status_code=201)
    def register(response: Response, payload: dict = Depends(read_form)):
        return authenticate(payload, response, True)

    @app.post("/api/auth/login")
    def login(response: Response, payload: dict = Depends(read_form)):
        return authenticate(payload, response, False)

    @app.get("/api/auth/session")
    def session(user: dict = Depends(current)):
        return {"authenticated": True, **data.get_avatar(user["id"], user["english_level"])}

    @app.post("/api/auth/logout", status_code=204)
    def logout(request: Request):
        try:
            backend.logout(current(request))
        except HTTPException as error:
            if error.status_code != 401:
                raise
        response = Response(status_code=204)
        response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="strict")
        return response

    return current_user, data


if __name__ == "__main__":
    initialize(load_backend())
