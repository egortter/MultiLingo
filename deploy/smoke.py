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
    headers = default_headers.copy()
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


def check_listening():
    check(b"src/listening.js" in get("/listening.html", kind="html"))
    for ext, kind in (("js", "javascript"), ("css", "css")):
        check(len(get("/src/listening." + ext, kind=kind)) > 80)
    catalog = get("/api/listening")
    samples = {}
    for item in catalog:
        check(set(item) == {"id", "block", "number", "instruction", "statements", "questions"})
        check(item["block"] in ("1", "2", "3-9") and item["instruction"])
        check(item["number"].isascii() and item["number"].isdigit())
        check(item["id"] == item["block"] + "-" + item["number"])
        check(all(set(q) == {"text", "options"} for q in item["questions"]))
        samples.setdefault(item["block"], item["id"])
    for block in ("1", "2", "3-9"):
        path = "/api/listening/" + samples[block]
        request = Request(base + path + "/recording", headers={**default_headers, "Range": "bytes=32-63"})
        with clients[0].open(request, timeout=15) as response:
            check(response.status == 206 and response.headers.get_content_type() == "audio/mpeg")
            check(response.headers.get("Content-Range", "").startswith("bytes 32-63/"))
            check(len(response.read(33)) == 32)
        get(path + "/voice/" + ("q3-1" if block == "3-9" else "s1"), kind="wav")
        answers = list(range(1, 7)) if block == "1" else [1] * 7
        result = get(path + "/check", {"answers": answers})
        check(len(result["correct"]) == result["total"] == len(answers))
        check(result["score"] == sum(a == b for a, b in zip(answers, result["correct"])))
    print("OK listening: %d exercises, 3 blocks, seeking, WAV, scoring" % len(catalog), flush=True)


def timeout(*args):
    raise TimeoutError


step = "setup"
try:
    start = time.monotonic()
    signal.signal(signal.SIGALRM, timeout)
    check(sys.argv[2:] in ([], ["--listening"]))
    listening = "--listening" in sys.argv[2:]
    signal.alarm(180 if listening else 80)
    base = sys.argv[1].rstrip("/")
    url = urlsplit(base)
    check(url.scheme == "https" and url.hostname and not (url.username or url.path or url.query or url.fragment))
    default_headers = {"User-Agent": "MultiLingo-Check/1.0", "Origin": base}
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

    if listening:
        step = "listening"
        check_listening()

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
    if "cards" in words:
        check(isinstance(words["cards"], list))
        get("/api/selection/audio", {"text": "station"}, kind="wav")
    else:
        check(words["learned"] and words["upcoming"])
        get("/api/vocabulary/audio?word=station", kind="wav")
    step = "games"
    game = get("/api/games/round")
    check(len(game["pairs"]) == len(game["letters"]) == 5)
    step = "speaking"
    page = get("/speaking.html", kind="html")
    check(b'id="interview"' in page and b"mode=london" not in page and b'id="demo"' not in page)
    check(b"/api/speaking/interviews" in get("/src/speaking.js", kind="javascript"))
    get("/src/speaking.css", kind="css")
    interviews = get("/api/speaking/interviews")
    check(interviews and all(len(row["questions"]) == 5 and row["title"] for row in interviews))
    step = "interview-audio"
    clip = get(f"/api/speaking/interviews/{interviews[0]['id']}/audio/1", kind="wav")
    print("OK dictionary, games, %d interviews, WAV synthesis" % len(interviews), flush=True)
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
