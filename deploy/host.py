"""HTTPS deployment wrapper, invoked with cwd=<release>/web_demo and python -I."""
import asyncio
import itertools
import os
from collections import OrderedDict, deque
from functools import partial
from pathlib import Path
from secrets import token_urlsafe
import sys
import time

import uvicorn
from fastapi import Request, Response
from starlette.responses import JSONResponse, RedirectResponse

PUBLIC_HOST = os.environ.get("PUBLIC_HOST")
HERE = Path.cwd()
sys.path.insert(0, str(HERE))
import app as demo

sessions = OrderedDict()
ids = itertools.count(1)
speech = asyncio.Lock()
recent = deque()
audio_loaded = False


async def visitor(request: Request, response: Response):
    """Bound anonymous demo state. No credentials or real accounts."""
    key = request.cookies.get("multilingo_demo")
    now = time.monotonic()
    while sessions and (next(iter(sessions.values()))[1] < now - 7200 or
                        (len(sessions) >= 1000 and key not in sessions)):
        _, (old, _) = sessions.popitem(last=False)
        with demo.data.lock:
            demo.data.profiles.pop(old, None)
            demo.data.attempts.pop(old, None)
    if key in sessions:
        uid = sessions.pop(key)[0]
    else:
        key, uid = token_urlsafe(24), next(ids)
        response.set_cookie("multilingo_demo", key, secure=True, httponly=True, samesite="strict")
    sessions[key] = (uid, now)
    with demo.data.lock:
        if uid in demo.data.attempts:
            del demo.data.attempts[uid][:-500]
    return uid


demo.app.dependency_overrides[demo.current_user] = visitor


def prepare_audio():
    # Keep local behaviour unchanged. Use the existing decoder limit on this host.
    global audio_loaded
    if not audio_loaded:
        from Audio import script_stt
        script_stt.recognize = partial(script_stt.recognize, max_seconds=120)
        audio_loaded = True


async def site(scope, receive, send):
    if scope["type"] != "http":
        return await demo.app(scope, receive, send)

    async def reply(status, message):
        await JSONResponse({"detail": message}, status_code=status,
                           headers={"Cache-Control": "no-store"})(scope, receive, send)

    path = scope["path"]
    # The HTTPS proxy owns X-Forwarded-Proto. Use a configured host, never the incoming Host.
    if PUBLIC_HOST and dict(scope["headers"]).get(b"x-forwarded-proto") == b"http":
        dest = "https://" + PUBLIC_HOST + scope["raw_path"].decode("ascii")
        if scope["query_string"]:
            dest += "?" + scope["query_string"].decode("ascii")
        return await RedirectResponse(dest, status_code=308)(scope, receive, send)
    if path == "/healthz":
        return await JSONResponse({"revision": HERE.parent.name},
                                  headers={"Cache-Control": "no-store"})(scope, receive, send)
    if path in {"/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"}:
        return await reply(404, "Страница не найдена")
    if scope["method"] not in {"GET", "HEAD", "POST", "PUT"}:
        return await reply(405, "Метод недоступен")

    async def secure_send(event):
        if event["type"] == "http.response.start":
            headers = [(key, value) for key, value in event["headers"] if key.lower() != b"cache-control"]
            headers.extend([
                (b"cache-control", b"private, no-store"),
                (b"x-content-type-options", b"nosniff"),
                (b"x-robots-tag", b"noindex, nofollow"),
                (b"referrer-policy", b"no-referrer"),
                (b"permissions-policy", b"microphone=(self), camera=(), geolocation=()"),
                (b"content-security-policy", b"default-src 'self'; style-src 'self' 'unsafe-inline'; "
                 b"img-src 'self' data:; media-src 'self' blob:; frame-ancestors 'none'; "
                 b"base-uri 'none'; form-action 'self'; object-src 'none'"),
            ])
            event["headers"] = headers
        await send(event)

    voice = path.rstrip("/") == "/api/speaking/transcribe"
    source = receive
    if scope["method"] in {"POST", "PUT"}:
        headers = dict(scope["headers"])
        if headers.get(b"sec-fetch-site", b"same-origin") not in {b"same-origin", b"none"}:
            return await reply(403, "Открой сайт напрямую")
        limit = 8 * 1024 * 1024 if voice else 8192
        if voice and speech.locked():
            return await reply(429, "Распознавание занято. Попробуй чуть позже.")
        if int(headers.get(b"content-length", b"0")) > limit:
            return await reply(413, "Слишком большой запрос")
        body = bytearray()
        try:
            async with asyncio.timeout(30):
                while True:
                    event = await receive()
                    if event["type"] == "http.disconnect":
                        return
                    body.extend(event.get("body", b""))
                    if len(body) > limit:
                        return await reply(413, "Слишком большой запрос")
                    if not event.get("more_body"):
                        break
        except TimeoutError:
            return await reply(408, "Не удалось получить запись")

        async def replay():
            nonlocal source
            if source is receive:
                return await receive()
            source = receive
            return {"type": "http.request", "body": bytes(body), "more_body": False}
        source = replay

    if voice and scope["method"] == "POST":
        now = time.monotonic()
        while recent and recent[0] < now - 60:
            recent.popleft()
        if speech.locked() or len(recent) >= 20:
            return await reply(429, "Распознавание занято. Попробуй через минуту.")
        recent.append(now)
        async with speech:
            await asyncio.to_thread(prepare_audio)
            return await demo.app(scope, source, secure_send)
    await demo.app(scope, source, secure_send)


if __name__ == "__main__":
    if "--check" in sys.argv:
        from fastapi.testclient import TestClient
        PUBLIC_HOST = "testserver"
        with TestClient(site, base_url="https://testserver") as client:
            redirect = client.get("/speaking.html?x=1", headers={"x-forwarded-proto": "http",
                                                                  "host": "other.invalid"},
                                  follow_redirects=False)
            if redirect.status_code != 308 or redirect.headers["location"] != "https://testserver/speaking.html?x=1":
                raise RuntimeError("https redirect")
            for path in ("/", "/speaking.html", "/src/speaking.js", "/api/lesson",
                         "/api/me", "/api/vocabulary", "/api/speaking", "/api/games/round"):
                if client.get(path).status_code != 200:
                    raise RuntimeError(path)
            if client.put("/api/me", json={"goal": "travel"}).status_code != 200 or \
                    client.get("/api/me").json().get("goal") != "travel":
                raise RuntimeError("session")
            if client.post("/api/attempts", content=b"a" * 8193).status_code != 413:
                raise RuntimeError("body limit")
    else:
        uvicorn.run(site, host="127.0.0.1", port=8080, access_log=False, proxy_headers=False,
                    server_header=False, limit_concurrency=32, ws="none")
