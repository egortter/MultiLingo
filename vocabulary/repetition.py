from datetime import datetime, timedelta
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db_Vocabulary import get_conn
from words import add_word

def update_word(word, last_res, user_id):
    conn = get_conn()

    row = conn.execute(
        "SELECT frequency_rank, easy_factor, repetitions, interval, next_due_at FROM cards WHERE word = ? AND user_id = ?", (word, user_id)
    ).fetchone()
    
    if not row:
        conn.close()
        add_word(word, user_id)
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