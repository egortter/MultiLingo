"""Расчёт повторения для словаря и сайта. Транзакцией управляет вызывающая сторона."""
from datetime import datetime, timedelta


def update_easy_factor(db, user_id, word, last_res, *, practice=False):
    row = db.execute("""
        SELECT frequency_rank, easy_factor, repetitions, interval,
               julianday(next_due_at) > julianday('now') FROM cards
        WHERE user_id=? AND word=? AND easy_factor<1e9
    """, (user_id, word)).fetchone()
    if row is None:
        return False

    rank, factor, repetitions, interval, early = row
    missed = 4 - last_res
    new_factor = max(1.3, factor + (0.1 - missed * (0.08 + missed * 0.02)))
    now = datetime.now()
    # Повторные победы в один день меняют лёгкость, но не отодвигают
    # ещё не наступившее повторение на месяцы. Ошибка всегда сбрасывает серию.
    if practice and early and last_res >= 2:
        db.execute("""
            UPDATE cards SET easy_factor=?, reviewed_at=?
            WHERE user_id=? AND word=? AND easy_factor<1e9
        """, (new_factor, now.isoformat(), user_id, word))
        return True
    if last_res >= 2:
        if repetitions == 0:
            interval = 1
        elif repetitions == 1:
            interval = 3 if last_res == 2 else 6
        else:
            interval = round(interval * factor)
        repetitions += 1
    else:
        repetitions, interval = 0, 1

    interval = max(1, round(interval * (1 - rank / 100 * 0.3)))
    interval = min(interval, (datetime.max - now).days)
    due = now + timedelta(days=interval)
    db.execute("""
        UPDATE cards SET easy_factor=?, repetitions=?, interval=?, reviewed_at=?, next_due_at=?
        WHERE user_id=? AND word=? AND easy_factor<1e9
    """, (new_factor, repetitions, interval, now.isoformat(), due.isoformat(), user_id, word))
    return True
