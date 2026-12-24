"""One HTTPS demo run. Uses two fresh cookie jars and synthetic data only."""
import json
import signal
import sys
import time
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPCookieProcessor, HTTPRedirectHandler, Request


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def check(ok):
    if not ok:
        raise ValueError("unexpected response")


def get(path, value=None, method=None, client=0, kind="json"):
    headers = {"User-Agent": "MultiLingo-Check/1.0", "Origin": base}
    if value is not None:
        if isinstance(value, bytes):
            headers["Content-Type"] = "audio/wav"
        else:
            headers["Content-Type"] = "application/json"
            value = json.dumps(value).encode()
    request = Request(base + path, value, headers, method=method)
    with clients[client].open(request, timeout=70) as response:
        check(response.status == 200 and kind in response.headers.get_content_type())
        body = response.read(4 * 1024 * 1024 + 1)
        check(0 < len(body) <= 4 * 1024 * 1024)
    if kind == "wav":
        check(len(body) > 44 and body[:4] == b"RIFF" and body[8:12] == b"WAVE")
    return json.loads(body) if kind == "json" else body


def timeout(*args):
    raise TimeoutError


step = "setup"
try:
    start = time.monotonic()
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(80)
    base = sys.argv[1].rstrip("/")
    url = urlsplit(base)
    check(url.scheme == "https" and url.hostname and not (url.username or url.path or url.query or url.fragment))
    clients = [build_opener(NoRedirect, HTTPCookieProcessor(CookieJar())) for _ in range(2)]

    pages = ("index", "lesson", "start", "vocabulary", "speaking", "games")
    for page in ("root", *pages):
        step = "html-" + page
        body = get("/" if page == "root" else "/" + page + ".html", kind="html")
        check(b"src/api.js" in body and b"src/style.css" in body and b"Multilingo" in body)
    for asset in ("api", "header", "home", *pages[1:], "style"):
        step = "asset-" + asset
        css = asset == "style"
        data = get("/src/" + asset + (".css" if css else ".js"), kind="css" if css else "javascript")
        check(len(data) > 80 and b"<html" not in data.lower())
    print("OK HTML 6 + root, CSS, JS", flush=True)

    step = "mode"
    health = get("/healthz")
    if health.get("accounts") is True:
        try:
            get("/api/auth/session")
        except HTTPError as error:
            check(error.code == 401)
            print("OK accounts active, anonymous access denied. No writes attempted.")
            sys.exit(0)
        raise ValueError("unexpected anonymous session")
    check(health.get("accounts") is False)

    step = "profile"
    profile = dict(goal="travel", occupation="school", interests=["music"], hobbies="demo")
    check(get("/api/me") == {} and get("/api/me", client=1) == {})
    check(get("/api/me", profile, "PUT")["saved"])
    check(get("/api/me") == profile and get("/api/me", client=1) == {})
    step = "lesson"
    task = get("/api/lesson")
    check("correct" not in task and len(task["choices"]) == 3)
    result = get("/api/attempts", dict(exercise_id=task["exercise_id"], answer="b"))
    check(result["correct"] and result["feedback"])
    progress = dict(attempts=1, correct=1, solved=1)
    check(result["progress"] == get("/api/me/progress") == progress)
    check(get("/api/me/progress", client=1) == dict(attempts=0, correct=0, solved=0))
    print("OK profile, lesson, attempts, session isolation", flush=True)

    step = "dictionary"
    words = get("/api/vocabulary")
    check(words["learned"] and words["upcoming"])
    step = "games"
    game = get("/api/games/round")
    check(len(game["pairs"]) == len(game["letters"]) == 5)
    step = "speaking"
    prompt = get("/api/speaking")
    check(prompt["example"] and prompt["line"])
    step = "word-audio"
    get("/api/vocabulary/audio?word=station", kind="wav")
    step = "example-audio"
    clip = get("/api/speaking/audio/example", kind="wav")
    print("OK dictionary, games, speaking, WAV synthesis", flush=True)
    step = "transcription"
    text = get("/api/speaking/transcribe", clip)["text"]
    check(isinstance(text, str) and len(text.strip().split()) >= 3)
    check(get("/api/me/progress") == progress)
    print("OK transcription, elapsed %.1fs" % (time.monotonic() - start))
except Exception as error:
    code = "HTTP %d" % error.code if isinstance(error, HTTPError) else type(error).__name__
    sys.exit("FAIL %s %s" % (step, code))
finally:
    signal.alarm(0)
