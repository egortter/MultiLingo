import requests
from db import get_conn
from ai import get_frequency, get_meaning, translate

def get_related(word):
    result = []
    
    for param in ["rel_ant", "rel_trg"]:
        cnt = 1
        
        if param == "rel_trg":
            cnt = 3
        
        resp = requests.get("https://api.datamuse.com/words", params={param: word, "max": cnt})
        
        for item in resp.json():
            result.append(item["word"])
            
    return result

def add_word(word, user_id):
    conn = get_conn()
    
    res = conn.execute("SELECT 1 FROM cards WHERE word = ? AND user_id = ?", (word, user_id)).fetchone()

    if res:
        conn.close()
        return
        
    freq = get_frequency(word)
    meaning = get_meaning(word)
    translation = translate(word)
    
    conn.execute("INSERT INTO cards (word, frequency_rank, meaning, translation, user_id) VALUES (?, ?, ?, ?, ?)", (word, freq, meaning, translation, user_id))    

    res = conn.execute("SELECT 1 FROM relatives WHERE word = ? AND user_id = ?", (word, user_id)).fetchone()
    if res:
        conn.execute("DELETE FROM relatives WHERE word = ? AND user_id = ?", (word, user_id))

    cand = get_related(word)
    for new_word in cand:
        res = conn.execute("SELECT 1 FROM relatives WHERE word = ? AND user_id = ?", (new_word, user_id)).fetchone()
        
        if not res:
            freq = get_frequency(new_word)
            conn.execute("INSERT INTO relatives (user_id, word, frequency_rank) VALUES (?, ?, ?)", (user_id, new_word, freq))

    conn.commit()
    conn.close()