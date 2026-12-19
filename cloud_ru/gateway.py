"""Учебный сервер MultiLingo. Один процесс с общим лимитом для всех клиентов."""
import asyncio
import json
import os
import secrets
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from .client import CloudError, generate


class Limits:
    DAILY_LIMIT = 1000

    def __init__(self, state_dir):
        self.counter = state_dir / "daily.json"
        self.recent = deque()
        self.active = 0

    def start(self, peer):
        # Вызывается до первого await в секции генерации одного цикла событий.
        now = time.monotonic()
        while self.recent and self.recent[0][0] <= now - 60:
            self.recent.popleft()
        if (self.active >= 3 or len(self.recent) >= 40
                or sum(address == peer for _, address in self.recent) >= 20):
            raise HTTPException(429, "Попробуй через минуту.")

        # После перезапуска сохраняется только дата и общее число попыток.
        day = datetime.now(timezone.utc).date().isoformat()
        count = 0
        try:
            if self.counter.exists():
                data = json.loads(self.counter.read_text())
                if data["date"] == day:
                    count = int(data["count"])
            if count >= self.DAILY_LIMIT:
                raise HTTPException(429, "Дневной лимит исчерпан.")
            tmp = self.counter.with_suffix(".tmp")
            tmp.write_text(json.dumps({"date": day, "count": count + 1}))
            tmp.replace(self.counter)
        except (OSError, ValueError, TypeError, KeyError):
            raise HTTPException(503, "Счётчик временно недоступен.") from None
        self.recent.append((now, peer))
        self.active += 1


async def read_body(request):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Ожидается JSON.")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 16384:
            raise HTTPException(413, "Слишком большой запрос.")
        raw.extend(chunk)
    try:
        return json.loads(raw)
    except (ValueError, RecursionError):
        raise HTTPException(422, "Проверь JSON.") from None


def create_app(cloud_key: str, access_token: str, state_dir: Path):
    if not cloud_key or len(access_token) < 32 or cloud_key == access_token:
        raise RuntimeError("Проверь ключ модели и отдельный секрет группы.")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    limits = Limits(state_dir)

    def authorize(request):
        value = request.headers.get("authorization", "")
        if not value.isascii() or not secrets.compare_digest(value, "Bearer " + access_token):
            raise HTTPException(401, "Нет доступа.")

    @app.post("/v1/status")
    async def status(request: Request):
        authorize(request)
        return {"ready": True}

    def require_practice():
        # На отдельной установке владелец сам включает тестирование.
        if not (state_dir / "practice.enabled").is_file():
            raise HTTPException(503, "Учебный режим отключён.")

    @app.post("/v1/practice/status")
    async def practice_status():
        require_practice()
        return {"ready": True}

    @app.post("/v1/practice/ask")
    async def practice_ask(request: Request):
        require_practice()
        return await answer_request(request, practice=True)

    @app.post("/v1/ask")
    async def ask(request: Request):
        authorize(request)
        return await answer_request(request, practice=False)

    async def answer_request(request, *, practice):
        try:
            data = await asyncio.wait_for(read_body(request), timeout=10)
        except asyncio.TimeoutError:
            raise HTTPException(408, "Истекло время чтения.") from None
        if not isinstance(data, dict) or set(data) != {"prompt"}:
            raise HTTPException(422, "Нужно только поле prompt.")
        prompt = data["prompt"]
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 3000:
            raise HTTPException(422, "Введите от 1 до 3000 символов.")
        limits.start(request.client.host if request.client else "unknown")
        try:
            if practice:
                answer = await run_in_threadpool(generate, prompt, cloud_key, practice=True)
            else:
                answer = await run_in_threadpool(generate, prompt, cloud_key)
            if len(answer.encode("utf-8")) > 24000 or cloud_key in answer or access_token in answer:
                raise CloudError("Недопустимый ответ.")
        except (CloudError, ValueError):
            raise HTTPException(502, "Не удалось выполнить генерацию.") from None
        finally:
            limits.active -= 1
        return {"answer": answer}

    return app


if __name__ == "__main__":
    import uvicorn

    folder = Path(os.environ["CREDENTIALS_DIRECTORY"])
    service = create_app(
        (folder / "multilingo-cloud").read_text(encoding="ascii").strip(),
        (folder / "multilingo-access").read_text(encoding="ascii").strip(),
        Path(os.environ["STATE_DIRECTORY"]),
    )
    uvicorn.run(
        service, host="0.0.0.0", port=8443, access_log=False, proxy_headers=False,
        ssl_certfile=str(folder / "multilingo-cert"), ssl_keyfile=str(folder / "multilingo-tls"),
        limit_concurrency=40, timeout_keep_alive=5, server_header=False,
    )
