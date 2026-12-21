from db import get_conn
from datetime import datetime, timedelta
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.db import get_connection


from ai import topic

def update_word(word, last_res, user_id):
    conn = get_conn()

    row = conn.execute(
        "SELECT frequency_rank, easy_factor, repetitions, interval, next_due_at FROM cards WHERE word = ? AND user_id = ?", (word, user_id)
    ).fetchone()
    
    if not row:
        conn.close()
        return

    fr, ef, rep, inter, t = row

    if last_res >= 2:
        if rep == 0:
            inter = 1
        elif rep == 1:
            if last_res == 2:
                inter = 3
            else:
                inter = 6
        else:
            inter = round(inter * ef)

        rep += 1
    else:
        rep = 0
        inter = 1

    ef = ef + (0.1 - (4 - last_res) * (0.08 + (4 - last_res) * 0.02))
    ef = max(1.3, ef) 
    
    fr = 1 - (fr / 100) * 0.3 
    inter = max(1, round(inter * fr))

    t = datetime.now().isoformat()
    nxt = (datetime.fromisoformat(t) + timedelta(days = inter)).isoformat()

    conn.execute("UPDATE cards SET easy_factor = ?, repetitions = ?, interval = ?, reviewed_at = ?, next_due_at = ? WHERE word = ? AND user_id = ?", (ef, rep, inter, t, nxt, word, user_id))        
    conn.commit()
    conn.close()
    
def update_easy_factor(word, last_res, user_id, type="тут тип игры"):
    update_word(word, last_res, user_id)
    
def get_topic(user_id):
    conn = get_conn()
    
    rows = conn.execute("SELECT word, frequency_rank, easy_factor, next_due_at, reviewed_at FROM cards WHERE user_id = ?", (user_id, )).fetchall()
    
    conn.close()
    
    table_words = "\n".join(str(row) for row in rows)
    
    # with get_connection() as conn2:
    #     rows = conn2.execute(
    #         "SELECT name, priority FROM interests WHERE user_id = ?",
    #         (user_id,)
    #     ).fetchall()
    #     table_interests = "\n".join(str(row) for row in rows) or "пока пусто"

    #     rows = conn2.execute(
    #         "SELECT display, next_review_at, status FROM goals WHERE user_id = ?",
    #         (user_id,)
    #     ).fetchall()
    #     table_goals = "\n".join(str(row) for row in rows) or "пока пусто"
    
    table_goals = table_interests = "пока пусто"
    
    return topic(table_words, table_goals, table_interests)