import requests

from db_Vocabulary import get_conn
from ai import get_everything, get_frequency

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

def add_word(word, user_id, meaning = "-", translation = "-", freq = "-"):
    conn = get_conn()
    
    res = conn.execute("SELECT 1 FROM cards WHERE word = ? AND user_id = ?", (word, user_id)).fetchone()

    if res:
        conn.close()
        return
    
    if freq == "-":
        info = get_everything(word)
            
        freq = get_frequency(word)
        meaning = info["meaning"]
        translation = info["translation"]
                
    
    conn.execute("INSERT INTO cards (word, frequency_rank, meaning, translation, user_id) VALUES (?, ?, ?, ?, ?)", (word, freq, meaning, translation, user_id))    

    res = conn.execute("SELECT 1 FROM relatives WHERE word = ? AND user_id = ?", (word, user_id)).fetchone()
    if res:
        conn.execute("DELETE FROM relatives WHERE word = ? AND user_id = ?", (word, user_id))

    cand = get_related(word)
    for new_word in cand:
        res = conn.execute("""
            SELECT 1 FROM relatives WHERE word = ? COLLATE NOCASE AND user_id = ?
            UNION ALL SELECT 1 FROM cards WHERE word = ? COLLATE NOCASE AND user_id = ?
        """, (new_word, user_id, new_word, user_id)).fetchone()
        
        if not res:
            info = get_everything(new_word)
                        
            freq = get_frequency(new_word)
            meaning = info["meaning"]
            translation = info["translation"]
            conn.execute("INSERT INTO relatives (user_id, word, frequency_rank, meaning, translation) VALUES (?, ?, ?, ?, ?)", (user_id, new_word, freq, meaning, translation))

    conn.commit()
    conn.close()