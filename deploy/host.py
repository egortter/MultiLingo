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
from tempfile import TemporaryDirectory

import uvicorn
from fastapi import Request, Response
from starlette.responses import FileResponse, JSONResponse, RedirectResponse

PUBLIC_HOST = os.environ.get("PUBLIC_HOST")
HERE = Path.cwd()
# Decide the database location before importing application code. Older releases
# can still start as guests during rollback even if site.env has already changed.
CHECK = __name__ == "__main__" and "--check" in sys.argv
ENABLED = os.environ.get("MULTILINGO_AUTH_ENABLED") == "1"
AUTH = ENABLED if CHECK else (HERE.parent / ".auth-enabled").is_file()
if AUTH and not ENABLED:
    raise RuntimeError("Account release requires explicit approval")
if CHECK or not AUTH:
    scratch = TemporaryDirectory()
    os.environ["MULTILINGO_DB_PATH"] = str(Path(scratch.name) / "demo.sqlite3")
elif os.environ.get("MULTILINGO_DB_PATH") != "/var/lib/multilingo-web/site.sqlite3":
    raise RuntimeError("Account storage is not configured")

sys.path.insert(0, str(HERE))
import app as demo

# Optional, read-only sample while the checkout has no account screen.
# The shared api.js of the current course must stay untouched.
preview = {}
if not AUTH and not (HERE / "static/auth.html").exists():
    folder = Path(__file__).parent / "auth-preview"
    if folder.is_dir():
        preview = {"/auth.html": folder / "auth.html", "/src/preview-api.js": folder / "api.js",
                   "/src/auth.css": folder / "auth.css", "/src/auth.js": folder / "auth.js"}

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


# FastAPI may keep APIRouter routes nested. Inspect published paths and also
# check the actual responses during the isolated preflight.
routes = demo.app.openapi()["paths"]
if AUTH:
    for name in ("register", "login", "logout", "session"):
        method = "get" if name == "session" else "post"
        if method not in routes.get("/api/auth/" + name, {}):
            raise RuntimeError("Incomplete account API")
else:
    if any(path.startswith("/api/auth/") for path in routes):
        raise RuntimeError("Review the account API before enabling it")
    demo.app.dependency_overrides[demo.current_user] = visitor


def prepare_audio():
    global audio_loaded
    if not audio_loaded:
        if hasattr(demo.voice, "MAX_SECONDS"):
            demo.voice.MAX_SECONDS = 120
        else:
            # A rollback can still serve the release with the old recognizer.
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
    if not AUTH and path.startswith("/api/auth/"):
        return await reply(404, "Вход пока не подключён")
    if path == "/healthz":
        return await JSONResponse({"revision": HERE.parent.name, "accounts": AUTH},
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

    if path in preview and scope["method"] in {"GET", "HEAD"}:
        return await FileResponse(preview[path])(scope, receive, secure_send)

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


def check_audio(client):
    # Use a bundled sample so the isolated check need only load one model.
    sample = HERE.parent / "Audio/sherpa-onnx-zipformer-gigaspeech-2023-12-12/test_wavs/1221-135766-0002.wav"
    clip = sample.read_bytes()

    def recognize():
        return client.post("/api/speaking/transcribe", content=clip, headers={"Content-Type": "audio/wav"})

    result = recognize()
    if result.status_code != 200 or len(result.json()["text"].split()) < 3:
        raise RuntimeError("speech recognition")
    if demo.voice.MAX_SECONDS != 120:
        raise RuntimeError("speech duration policy")
    # Replay the same 4.8 s clip with a shorter cap in this test process only.
    try:
        demo.voice.MAX_SECONDS = 1
        if recognize().status_code != 422:
            raise RuntimeError("speech duration limit")
    finally:
        demo.voice.MAX_SECONDS = 120


def check_accounts(client):
    """Test only inside the private temporary database created for --check."""
    def expect(path, status, method="GET", **kwargs):
        response = client.request(method, path, follow_redirects=False, **kwargs)
        if response.status_code not in status:
            raise RuntimeError(f"{path}: {response.status_code}")
        return response

    expect("/api/auth/session", {401})
    expect("/api/me", {401})
    expect("/api/me/progress", {401})
    expect("/api/vocabulary", {401})
    expect("/auth.html", {200})
    expect("/src/auth.js", {200})

    def sign_in(action, account):
        codes = {200, 201} if action == "register" else {200}
        result = expect("/api/auth/" + action, codes, "POST", json=account)
        cookie = result.headers.get("set-cookie", "").lower()
        flags = {item.strip() for item in cookie.split(";")[1:]}
        if not {"secure", "httponly", "samesite=strict", "path=/"} <= flags:
            raise RuntimeError("Session cookie flags")
        for response in (result, expect("/api/auth/session", {200})):
            body = response.json()
            if body.get("authenticated") is not True or set(body) != {"authenticated"}:
                raise RuntimeError("Unexpected authentication response")

    def sign_out():
        old = expect("/api/me", {200}).request.headers["cookie"]
        expect("/api/auth/logout", {204}, "POST")
        expect("/api/auth/session", {401}, headers={"Cookie": old})
        expect("/api/me", {401}, headers={"Cookie": old})

    # Verify identity with private profile data, without returning the login.
    students = []
    for goal in ("study", "travel"):
        account = {"login": "test" + os.urandom(4).hex(), "password": token_urlsafe(24)}
        sign_in("register", account)
        if expect("/api/me", {200}).json() != {}:
            raise RuntimeError("New account already has a profile")
        profile = {"goal": goal, "hobbies": "test-" + os.urandom(8).hex()}
        expect("/api/me", {200}, "PUT", json=profile)
        students.append((account, profile))
        sign_out()

    for index, (account, profile) in enumerate(students):
        sign_in("login", account)
        saved = expect("/api/me", {200}).json()
        if any(saved.get(key) != value for key, value in profile.items()):
            raise RuntimeError("Wrong profile after login")
        if index + 1 < len(students):
            sign_out()


if __name__ == "__main__":
    if CHECK:
        from fastapi.testclient import TestClient
        PUBLIC_HOST = "testserver"
        with TestClient(site, base_url="https://testserver") as client:
            redirect = client.get("/speaking.html?x=1", headers={"x-forwarded-proto": "http",
                                                                  "host": "other.invalid"},
                                  follow_redirects=False)
            if redirect.status_code != 308 or redirect.headers["location"] != "https://testserver/speaking.html?x=1":
                raise RuntimeError("https redirect")
            if AUTH:
                check_accounts(client)
            elif client.get("/api/auth/session").status_code != 404:
                raise RuntimeError("Unexpected account API in guest mode")
            for path in ("/", "/speaking.html", "/src/speaking.js", "/api/lesson",
                         "/api/me", "/api/vocabulary", "/api/speaking", "/api/games/round"):
                if client.get(path).status_code != 200:
                    raise RuntimeError(path)
            if client.put("/api/me", json={"goal": "travel"}).status_code != 200 or \
                    client.get("/api/me").json().get("goal") != "travel":
                raise RuntimeError("session")
            if client.post("/api/attempts", content=b"a" * 8193).status_code != 413:
                raise RuntimeError("body limit")
            if hasattr(demo.voice, "MAX_SECONDS"):
                check_audio(client)
    else:
        uvicorn.run(site, host="127.0.0.1", port=8080, access_log=False, proxy_headers=False,
                    server_header=False, limit_concurrency=32, ws="none")
