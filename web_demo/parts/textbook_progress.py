"""Course progress by source. Reuse the account service for scores, goals and streaks."""
from contextlib import nullcontext
from datetime import date, datetime, timedelta, timezone

LABELS = {
    "listening": "Listening", "speaking": "Speaking", "reading": "Reading",
    "writing": "Writing", "grammar": "Grammar", "vocabulary": "Vocabulary",
    "minigame_crossword": "Crossword", "minigame_fillword": "Fillword",
    "flashcards": "Flashcards", "minigame_snake": "Snake", "minigame_wordblast": "Word Blast",
}


def initialize(db):
    # Practice tracks the current question. These links persist through corrections.
    db.execute("""
        CREATE TABLE IF NOT EXISTS textbook_attempts (
            attempt_id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL, level TEXT NOT NULL, task TEXT NOT NULL,
            ticket TEXT NOT NULL, review INTEGER NOT NULL CHECK (review IN (0, 1)),
            UNIQUE(user_id, ticket),
            FOREIGN KEY (attempt_id, user_id) REFERENCES attempts(id, user_id) ON DELETE CASCADE
        )
    """)
    db.execute("""CREATE INDEX IF NOT EXISTS textbook_attempts_by_task
                  ON textbook_attempts(user_id, level, task, review)""")


def record(backend, db, uid, task, request, correct, review):
    payload = backend.AttemptCreate(
        activity_type=task["activity"], score=int(correct), max_score=1,
        duration_seconds=request.duration_seconds,
        observations=[dict(item_type="topic", key=f"textbook:{task['id']}",
                           display=f"Textbook · {task['level']} · {task['title']}",
                           is_correct=correct)],
    )
    # One transaction covers the grade, the attempt, its source and all counters.
    attempt = backend.record_attempt(payload, {"id": uid}, nullcontext(db))
    db.execute("""
        INSERT INTO textbook_attempts(attempt_id, user_id, level, task, ticket, review)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (attempt["id"], uid, task["level"], task["id"], request.attempt, review))


def _aggregate(backend, rows, today):
    types = {}
    for row in rows:
        types.setdefault(row["activity_type"], []).append(row)
    since = (today - timedelta(days=29)).isoformat()
    return {
        "overall": backend._summary(rows, today),
        "activities": {key: backend._summary(items, today) for key, items in types.items()},
        "daily": [dict(row) for row in rows if row["day"] >= since],
    }


def _source(backend, db, uid, today, table):
    # Source is determined by the server, never by a user-supplied activity name.
    assert table in ("lesson_attempts", "textbook_attempts")
    rows = db.execute(f"""
        SELECT substr(a.created_at, 1, 10) AS day, a.activity_type,
               SUM(a.duration_seconds) AS total_seconds, COUNT(*) AS attempts_count,
               SUM(CASE WHEN a.max_score > 0 AND a.score IS NOT NULL
                        THEN 100.0 * a.score / a.max_score ELSE 0 END) AS score_sum,
               COUNT(CASE WHEN a.max_score > 0 THEN a.score END) AS score_max_count
        FROM {table} AS source JOIN attempts AS a
          ON a.id = source.attempt_id AND a.user_id = source.user_id
        WHERE source.user_id = ? AND substr(a.created_at, 1, 10) <= ?
        GROUP BY day, a.activity_type ORDER BY day, a.activity_type
    """, (uid, today.isoformat())).fetchall()
    return _aggregate(backend, rows, today)


def report(backend, uid, bank):
    stats = backend.stats(user={"id": uid})
    today = (date.fromisoformat(stats["today"]) if "today" in stats
             else datetime.now(timezone.utc).date())
    with backend.get_connection() as db:
        db.execute("BEGIN")
        # Older standalone installations only expose the per-day aggregates.
        if "overall" not in stats:
            rows = db.execute("""
                SELECT day, activity_type, total_seconds, attempts_count, score_sum, score_max_count
                FROM daily_stats WHERE user_id = ? AND day <= ? ORDER BY day, activity_type
            """, (uid, today.isoformat())).fetchall()
            stats.update(_aggregate(backend, rows, today))
            stats["today"] = today.isoformat()
            stats["profile_level"] = db.execute(
                "SELECT english_level FROM users WHERE id = ?", (uid,)).fetchone()[0]
        if any(kind.startswith("minigame_") for kind in stats["activities"]):
            from parts import game_progress, word_store
            game_progress.attach_mistakes(db, uid, stats["activities"], word_store.hidden_words(db, uid))
        has_lessons = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='lesson_attempts'"
        ).fetchone()
        personal = (_source(backend, db, uid, today, "lesson_attempts") if has_lessons
                    else _aggregate(backend, [], today))
        textbook = _source(backend, db, uid, today, "textbook_attempts")
        # Old completions had no timestamp. Keep them out of dated attempts and streaks.
        levels = {level: dict(level=level, completed=0, total=len(tasks), mistakes=0)
                  for level, tasks in bank.items()}
        legacy = 0
        for row in db.execute("""
            SELECT p.level, p.task, p.correct, NOT EXISTS (
                SELECT 1 FROM textbook_attempts t WHERE t.user_id=p.user_id AND
                    t.level=p.level AND t.task=p.task AND t.review=0
            ) AS legacy
            FROM book_practice p WHERE p.user_id=? AND (p.choice IS NOT NULL OR p.review=1)
        """, (uid,)):
            level = row["level"]
            if row["task"] in bank.get(level, {}):
                levels[level]["completed"] += 1
                levels[level]["mistakes"] += int(row["correct"] == 0)
                legacy += row["legacy"]
        textbook.update(levels=list(levels.values()), legacy_completed=legacy)
    labels = LABELS.copy()
    for key in stats["activities"]:
        labels.setdefault(key, key.replace("_", " ").title())
    return {**stats, "activity_labels": labels, "sources": {"personal": personal, "textbook": textbook}}
