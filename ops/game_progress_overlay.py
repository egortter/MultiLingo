"""Apply a reviewed game update to STAGED copies of the 6b39065 hosted site and account API.

Use the source tree for the new game files. Keep the existing hosted login, course,
dictionary and study timer. Never run on the active release or on a working DB.
"""
from pathlib import Path
import shutil
import sys


SOURCE = Path(__file__).resolve().parents[1]
COPY = ("parts/games.py", "parts/snake_check.py", "parts/game_progress.py", "test_puzzle_progress.py",
        "test_game_mistakes.py", "static/src/wordblast.js", "static/src/crossword.js", "static/src/fillword.js")
WEB = ["web_demo/" + name for name in (*COPY, "app.py", "account_data.py", "parts/data.py",
                                      "parts/textbook_progress.py", "static/src/stats.js")]


def edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise ValueError(f"Different base for {path.name} at {old[:40]}")
    path.write_text(text.replace(old, new), encoding="utf-8")


def stats(web):
    report = web / "parts/textbook_progress.py"
    edit(report, '    "flashcards": "Flashcards",', '''    "minigame_crossword": "Crossword", "minigame_fillword": "Fillword",
    "flashcards": "Flashcards",''')
    edit(report, '        has_lessons = db.execute(', '''        from parts import game_progress, word_store
        game_progress.attach_mistakes(db, uid, stats["activities"], word_store.hidden_words(db, uid))
        has_lessons = db.execute(''')
    js = web / "static/src/stats.js"
    edit(js, '    minigame_snake: ', '''    minigame_crossword: "Each solved puzzle counts once. Hints and game points don’t affect accuracy.",
    minigame_fillword: "Find all the words to finish a round. A missed selection doesn’t count as a word mistake.",
    minigame_snake: ''')
    edit(js, "Try every activity on the same day.", "Try 9 different activities on the same day.")
    edit(js, '    snake_first: ', '''    crossword_first: ["Crossword", "Complete a crossword."],
    fillword_first: ["Fillword", "Find every word on a Fillword board."],
    snake_first: ''')
    edit(js, '      : "Each checked answer counts as one attempt, including retries.");',
         '''      : "Each checked answer counts as one attempt, including retries.");
    if (summary.recent_mistakes?.length) {
      const line = document.createElement("strong");
      line.textContent = "Recently missed · " + summary.recent_mistakes.join(", ");
      $("practice-rule").append(document.createElement("br"), line);
    }''')


def prepare(web, backend):
    if (web.resolve() in (Path("/opt/multilingo-web/current/web_demo").resolve(), SOURCE / "web_demo")
            or backend.resolve() == Path("/opt/multilingo-accounts/backend").resolve()):
        raise RuntimeError("Expected disposable staging directories")
    for name in COPY:
        shutil.copyfile(SOURCE / "web_demo" / name, web / name)
    # Replace only the game routes. The hosted demo has extra routes for other activities.
    path = web / "app.py"
    def routes(file, start):
        src = file.read_text()
        return src[src.index(start):src.index('@app.get("/api/games/round")')]
    edit(path, routes(path, "class SnakeCheck(BaseModel):"),
         routes(SOURCE / "web_demo/app.py", "from parts import game_progress"))
    guest = web / "parts/data.py"
    signature = "def save_activity(user_id, activity_type, duration_seconds, score=None, max_score=None"
    edit(guest, signature + "):", signature + ", *, observations=()):")
    adapter = web / "account_data.py"
    old = adapter.read_text()
    old = old[old.index("    def save_activity("):old.index("    def record_listening(")]
    new = (SOURCE / "web_demo/account_data.py").read_text()
    new = new[new.index("    def save_activity("):new.index("    def save_attempt(")]
    edit(adapter, old, new)
    stats(web)
    # Keep the existing hosted activity types, history, mastery awards and other thresholds.
    edit(backend / "app/schemas.py", '"flashcards", "minigame_snake", "minigame_wordblast"',
         '"flashcards", "minigame_snake", "minigame_wordblast",\n    "minigame_crossword", "minigame_fillword"')
    api = backend / "app/main.py"
    # The hosted site used nine types. Previously earned daily awards must stay unlocked.
    edit(api, "Попробуй все типы активности за один день", "Попробуй 9 разных типов активности за один день")
    edit(api, 'ctx["max_types_in_day"] >= len(ALLOWED_ACTIVITY_TYPES)', 'ctx["max_types_in_day"] >= 9')
    edit(api, 'ctx["max_types_in_day"], len(ALLOWED_ACTIVITY_TYPES)', 'ctx["max_types_in_day"], 9')
    edit(api, '    add("snake_first",', '''    crossword = activities.get("minigame_crossword", {}).get("count", 0)
    fillword = activities.get("minigame_fillword", {}).get("count", 0)
    add("crossword_first", "Crossword", "Реши первый кроссворд", crossword >= 1, crossword, 1)
    add("fillword_first", "Fillword", "Реши первый филворд", fillword >= 1, fillword, 1)
    add("snake_first",''')
    edit(api, '            WHERE a.user_id = ?\n              AND (',
         """            WHERE a.user_id = ?
              AND a.activity_type NOT GLOB 'minigame_*'
              AND (""")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
