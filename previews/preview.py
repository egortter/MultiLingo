"""Local UI preview • python previews/preview.py • http://localhost:18761/

One process, one throwaway SQLite database. Only the vocabulary worker and
speech models are replaced here. No sample data or theme assets are deployed
by web_demo. Stop the process to discard all changes.
"""
from datetime import datetime, timedelta, timezone
from html import escape
import os
from pathlib import Path
import secrets
import shutil
import sys
from tempfile import TemporaryDirectory

from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse

ROOT = Path(__file__).resolve().parents[1]
STUDIO = ROOT / "previews" / "studio"
URL = "http://localhost:18761"
STUDIO_HEAD = """<link rel="stylesheet" href="/studio/studio.css">
<script defer src="/studio/studio.js"></script>"""
SWITCH_STYLE = """<style>
body { padding-bottom: 60px }
a.preview-switch {
  position: fixed; right: 12px; bottom: max(12px, env(safe-area-inset-bottom)); z-index: 99;
  display: inline-block; padding: 10px 15px; border-radius: 24px; background: #192330;
  color: white; font: 600 13px/1.3 system-ui, sans-serif; text-decoration: none;
  box-shadow: 0 3px 14px #0002; border: 1px solid #fff5;
}
a.preview-switch:hover { background: #374965 }
a.preview-switch:focus-visible { outline: 3px solid #5b86fa; outline-offset: 3px }
</style>"""

# Five saved words per Word Blast difficulty, then four suggested words.
WORDS = {
    "bridge": ("мост", "A structure that takes a road or path over water.",
                {"en": "We crossed the bridge on foot.", "ru": "Мы перешли мост пешком."}),
    "ticket": ("билет", "A pass that lets you travel or enter a place.",
                {"en": "Keep your ticket until you leave the train.", "ru": "Сохраните билет до выхода из поезда."}),
    "train": ("поезд", "A line of vehicles that travels on rails.",
               {"en": "The last train leaves at midnight.", "ru": "Последний поезд отправляется в полночь."}),
    "map": ("карта", "A drawing that shows where places are.",
             {"en": "Can you find the station on this map?", "ru": "Ты можешь найти вокзал на этой карте?"}),
    "island": ("остров", "A piece of land surrounded by water.",
                {"en": "We took a boat to the island.", "ru": "Мы добрались до острова на лодке."}),
    "journey": ("путешествие", "A trip from one place to another.",
                 {"en": "Our journey began at sunrise.", "ru": "Наше путешествие началось на рассвете."}),
    "station": ("вокзал", "A place where trains stop for passengers.",
                 {"en": "Meet me outside the station.", "ru": "Встреть меня перед вокзалом."}),
    "suitcase": ("чемодан", "A case for carrying clothes on a trip.",
                  {"en": "My suitcase is heavier than yours.", "ru": "Мой чемодан тяжелее твоего."}),
    "passport": ("паспорт", "An official document for travel abroad.",
                  {"en": "I put my passport in a safe place.", "ru": "Я положил паспорт в надёжное место."}),
    "adventure": ("приключение", "An exciting or unusual experience.",
                   {"en": "What an adventure that trip was!", "ru": "Каким же приключением оказалась эта поездка!"}),
    "destination": ("место назначения", "The place you are travelling to.",
                     {"en": "Our final destination is London.", "ru": "Наш конечный пункт назначения — Лондон."}),
    "reservation": ("бронь", "An arrangement to keep a seat or room for you.",
                     {"en": "I made a reservation for two.", "ru": "Я забронировал столик на двоих."}),
    "accommodation": ("жильё", "A place to stay for a while.",
                       {"en": "We found cheap accommodation by the sea.", "ru": "Мы нашли недорогое жильё у моря."}),
    "sightseeing": ("осмотр достопримечательностей", "Visiting interesting places.",
                     {"en": "We went sightseeing in Rome.", "ru": "В Риме мы осматривали достопримечательности."}),
    "underground": ("метро", "A railway below the streets of a city.",
                     {"en": "Take the underground to the museum.", "ru": "Поезжайте до музея на метро."}),
    "platform": ("платформа", "The place where you wait for a train.",
                  {"en": "The train leaves from platform six.", "ru": "Поезд отправляется с шестой платформы."}),
    "harbour": ("гавань", "A sheltered area where boats can stay.",
                 {"en": "A small ship entered the harbour.", "ru": "В гавань вошёл небольшой корабль."}),
    "luggage": ("багаж", "The bags you take on a journey.",
                 {"en": "Where can I leave my luggage?", "ru": "Где я могу оставить багаж?"}),
    "departure": ("отправление", "The act of leaving a place.",
                   {"en": "The fog delayed our departure.", "ru": "Туман задержал наше отправление."}),
}


def seed(backend, word_store):
    backend.init_db()
    account = backend.register(backend.UserRegister(
        login=secrets.token_hex(16), password=secrets.token_urlsafe(32),
        display_name="Alex", native_language="Russian", learning_goal="travel",
        english_level="B1", study_frequency="Каждый день",
    ))
    uid = account["user"]["id"]
    now = datetime.now(timezone.utc)
    with backend.get_connection() as db:
        db.executemany("INSERT INTO interests(user_id, name) VALUES (?, ?)",
                       [(uid, name) for name in ("music", "film", "games")])
        word_store.initialize(db)
        for rank, (word, (translation, meaning, _)) in enumerate(WORDS.items(), 1):
            table = "cards" if rank <= 15 else "relatives"
            db.execute(f"""INSERT INTO {table}(user_id,word,translation,meaning,frequency_rank)
                           VALUES (?,?,?,?,?)""", (uid, word, translation, meaning, rank))

        # Seed history before accounts.initialize. The real startup code builds
        # daily_stats and user_streaks from attempts, just like an older database.
        history = {}
        for days_ago in range(29, -1, -1):
            if days_ago in {27, 24, 23, 18, 9, 5}:
                continue
            day = (now - timedelta(days=days_ago)).replace(hour=0, minute=0, second=0, microsecond=0)
            for index in range(2 + days_ago % 4):
                moment = min(now, day + timedelta(hours=9 + days_ago % 10, minutes=index * 5))
                stamp = moment.isoformat(timespec="milliseconds").replace("+00:00", "Z")
                number = 101 + (days_ago + index) % 6
                key = f"lesson:{number}"
                correct = int(number != 106 and (days_ago + 3 * index) % 9 != 0)
                duration = 65 + (days_ago * 47 + index * 19) % 210
                attempt = db.execute("""INSERT INTO attempts
                    (user_id,activity_type,score,max_score,duration_seconds,created_at)
                    VALUES (?,?,?,1,?,?)""", (uid, key, correct, duration, stamp))
                db.execute("""INSERT INTO observations
                    (user_id,attempt_id,item_type,item_key,display,is_correct,created_at)
                    VALUES (?,?,'topic',?,?,?,?)""",
                    (uid, attempt.lastrowid, key, f"Exercise {number}", correct, stamp))
                history.setdefault(number, []).append((moment, correct))

        for number, attempts in history.items():
            mastery = None
            for moment, correct in attempts:
                mastery = backend._new_mastery(mastery, correct)
            wins = sum(score for _, score in attempts)
            status = backend._status_for(mastery, len(attempts), correct)
            db.execute("""INSERT INTO goals
                (user_id,item_type,item_key,display,mastery_score,attempts_count,correct_count,
                 wrong_count,priority,status,next_review_at,created_at,updated_at)
                VALUES (?,'topic',?,?,?,?,?,?,?,?,?,?,?)""",
                (uid, f"lesson:{number}", f"Exercise {number}", mastery, len(attempts), wins,
                 len(attempts) - wins, backend.PRIORITY_BY_STATUS[status], status,
                 backend._next_review_iso(moment, mastery, correct),
                 attempts[0][0].isoformat(), moment.isoformat()))
    return account


def offline_dictionary(request):
    """Simulate the worker protocol. The shared word_store still writes to SQLite."""
    action, word = request["action"], request["text"].lower()
    translation, meaning, example = WORDS.get(word, (
        "Preview only", "No offline definition for this word.",
        {"en": f"Today I learnt the word “{word}”.", "ru": f"Сегодня я выучил слово «{word}»."},
    ))
    if action == "translate":
        return {"translation": translation}
    cards = {row[0]: {"word": row[0], "meaning": row[1], "translation": row[2], "easy_factor": row[4]}
             for row in request["cards"]}
    relatives = {w: {"word": w, "meaning": m, "translation": t, "frequency_rank": rank}
                 for w, rank, m, t in request["relatives"]}
    if action == "list":
        return {"cards": list(cards.values()), "relatives": list(relatives.values())}
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    due = {row[0]: row for row in request["cards"] if datetime.fromisoformat(row[-1]) <= now}
    if action == "cards":
        return {"cards": [cards[w] for w in due], "total": len(cards)}
    if action == "answer":
        if word not in due:
            return {"saved": False}
        # Sample schedule only, no calls to the external model or dictionary service.
        row = due[word]
        days = (1, 2, 4, 7)[request["level"] - 1]
        review = [row[4], row[5] + 1, days, str(now), str(now + timedelta(days=days))]
        return {"saved": True, "_change": {"review": review}}
    card = cards.get(word) or relatives.get(word)
    if action == "add" or (action == "relative" and card):
        card = card or {"word": word, "meaning": meaning, "translation": translation}
        return {"added": word not in cards, "card": card, "_change": {"rank": card.get("frequency_rank", 1)}}
    if action in ("details", "definition") and card:
        return {**card, "example": example} if action == "details" else card
    from parts.vocabulary import MissingWord
    raise MissingWord


def no_speech(*args):
    raise RuntimeError("Speech models are disabled in this local preview")


def install_preview(app, cookie, backend, account):
    boot = secrets.token_hex(10)

    @app.middleware("http")
    async def preview(request, call_next):
        host = request.headers.get("host")
        if host == "127.0.0.1:18761":
            return RedirectResponse(str(request.url.replace(hostname="localhost")))
        if host != "localhost:18761":
            return PlainTextResponse("Local preview only", status_code=400)
        path = request.url.path
        if path in {"/docs", "/redoc", "/docs/oauth2-redirect"}:
            return PlainTextResponse("Offline preview", status_code=404)
        if path in {"/studio/studio.css", "/studio/studio.js"}:
            return FileResponse(STUDIO / Path(path).name, headers={"Cache-Control": "no-store"})

        response = await call_next(request)
        if (request.method != "GET" or response.status_code != 200
                or not response.headers.get("content-type", "").startswith("text/html")
                or not (path == "/" or path.endswith(".html"))):
            return response

        design = request.query_params.get("design", request.cookies.get("preview_design"))
        studio = design != "classic"
        target = "classic" if studio else "studio"
        query = escape(request.url.include_query_params(design=target).query)
        link = (f'<a class="preview-switch" href="?{query}">Sample data · '
                f'View {"classic" if studio else "Studio"}</a>')
        head = SWITCH_STYLE + (STUDIO_HEAD if studio else "")
        body = b"".join([part async for part in response.body_iterator]).decode()
        body = body.replace("</head>", head + "</head>", 1).replace("</body>", link + "</body>", 1)
        result = HTMLResponse(body, headers={
            "Cache-Control": "private, no-store",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                       "img-src 'self' data:; media-src 'self' blob:; frame-ancestors 'none'",
            "Permissions-Policy": "microphone=()",
        })
        result.set_cookie("preview_design", "studio" if studio else "classic", samesite="strict", httponly=True)
        if path != "/auth.html" and (request.cookies.get("preview_boot") != boot or not request.cookies.get(cookie)):
            # Separate browser sessions, so signing out in one doesn't revoke the others.
            token = account.pop("access_token", None) or backend._create_session(account["user"]["id"])
            result.set_cookie("preview_boot", boot, samesite="strict", httponly=True)
            result.set_cookie(cookie, token, samesite="strict", httponly=True)
        return result


def create_app(folder):
    """Use once, with a new private TemporaryDirectory, in a dedicated process."""
    folder = Path(folder).resolve()
    backend = folder / "backend"
    (backend / "app").mkdir(parents=True)
    for source in (ROOT / "app").glob("*.py"):
        shutil.copyfile(source, backend / "app" / source.name)

    database = str(folder / "preview.sqlite3")
    os.environ.update(MULTILINGO_ACCOUNT_MODE="1", MULTILINGO_LOOPBACK_TEST="1",
                      MULTILINGO_BACKEND_DIR=str(backend), PYTHON_DOTENV_DISABLED="1",
                      MULTILINGO_DB_PATH=database, ENGLISH_APP_DB_PATH=database,
                      JWT_SECRET_KEY=secrets.token_urlsafe(48), MULTILINGO_LOGIN_KEY=secrets.token_urlsafe(48))
    sys.path.insert(0, str(ROOT / "web_demo"))
    import accounts
    from parts import vocabulary, voice, word_store
    accounts.COOKIE = "multilingo_preview_session"
    api = accounts.load_backend()
    account = seed(api, word_store)
    vocabulary._invoke = offline_dictionary
    voice.synthesize = voice.transcribe = no_speech
    from app import app
    install_preview(app, accounts.COOKIE, api, account)
    return app


if __name__ == "__main__":
    import uvicorn
    with TemporaryDirectory(prefix="multilingo-preview-") as directory:
        site = create_app(directory)
        print(URL, flush=True)
        uvicorn.run(site, host="127.0.0.1", port=18761, proxy_headers=False,
                    access_log=False, server_header=False, ws="none")
