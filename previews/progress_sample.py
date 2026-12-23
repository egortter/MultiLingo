"""Печатает ответ Progress для вымышленного ученика. Нужен только TestClient."""
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
from random import Random
import secrets
import shutil
import sys
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
# Минимум и максимум секунд на одну попытку, максимальный балл при наличии оценки.
PRACTICE = {
    "listening": (155, 290, 7), "speaking": (18, 48, None), "writing": (105, 235, 1),
    "reading": (70, 155, 1), "vocabulary": (12, 38, 1), "grammar": (25, 68, 1),
    "flashcards": (4, 17, None), "minigame_snake": (32, 110, None),
    "minigame_wordblast": (27, 74, None),
}


def history(db, uid):
    rng = Random(110)
    now = datetime.now(timezone.utc)
    for ago in range(41, -1, -1):
        if ago in {38, 35, 29, 27, 26, 22, 16, 8}:
            continue
        moment = (now - timedelta(days=ago)).replace(hour=rng.randint(6, 19), minute=0, second=0)
        kinds = rng.sample(list(PRACTICE), rng.randint(3, 6))
        if ago < 7:
            kinds = list(dict.fromkeys(["listening", "speaking", "writing", *kinds]))
        for kind in kinds:
            low, high, maximum = PRACTICE[kind]
            for _ in range(rng.randint(1, 2 if low >= 70 else 5)):
                seconds = rng.randint(low, high)
                moment += timedelta(seconds=seconds + 15)
                stamp = min(moment, now).isoformat(timespec="seconds")
                score = sum(rng.random() < 0.81 for _ in range(maximum)) if maximum else None
                row = db.execute("""INSERT INTO attempts
                    (user_id,activity_type,score,max_score,duration_seconds,created_at)
                    VALUES (?,?,?,?,?,?)""", (uid, kind, score, maximum, seconds, stamp))
                if maximum == 1:
                    db.execute("""INSERT INTO observations
                        (user_id,attempt_id,item_type,item_key,display,is_correct,created_at)
                        VALUES (?,?,'topic',?,?,?,?)""", (uid, row.lastrowid, kind, kind.title(), score, stamp))


def main(folder):
    backend = folder / "backend"
    (backend / "app").mkdir(parents=True)
    for source in (ROOT / "app").glob("*.py"):
        shutil.copyfile(source, backend / "app" / source.name)

    db_path = str(folder / "progress.sqlite3")
    os.environ.update(MULTILINGO_ACCOUNT_MODE="1", MULTILINGO_LOCAL_ONLY="1",
                      MULTILINGO_BACKEND_DIR=str(backend), MULTILINGO_DB_PATH=db_path,
                      ENGLISH_APP_DB_PATH=db_path, JWT_SECRET_KEY=secrets.token_urlsafe(48),
                      MULTILINGO_LOGIN_KEY=secrets.token_urlsafe(48))
    sys.path.insert(0, str(ROOT / "web_demo"))
    import accounts
    api = accounts.load_backend()
    api.init_db()
    account = api.register(api.UserRegister(login=secrets.token_hex(12), password=secrets.token_urlsafe(32),
                                            native_language="Russian", learning_goal="travel", english_level="B1",
                                            study_frequency="Daily"))
    with api.get_connection() as db:
        history(db, account["user"]["id"])

    # При запуске сайт сам восстанавливает дневную статистику из истории.
    from app import app
    with TestClient(app, base_url="https://testserver") as client:
        client.cookies.set(accounts.COOKIE, account["access_token"])
        result = client.get("/api/v1/stats")
        result.raise_for_status()
        print(result.text)


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        main(Path(temp).resolve())
