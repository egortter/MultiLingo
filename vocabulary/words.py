import sqlite3 as sq3
import requests
from ai import get_frequency, get_meaning

def get_related(word):
    result = []
    
    for param in ["rel_syn", "rel_ant", "rel_trg"]:
        resp = requests.get("https://api.datamuse.com/words", params={param: word, "max": 3})
        
        for item in resp.json():
            result.append(item["word"])
            
    return result

# функция для добавления нового слова
def add_word(word):
    conn = sq3.connect("dictionary.db")
    
    res = conn.execute("SELECT 1 FROM cards WHERE word = ?", (word, )).fetchone()

    if res:
        conn.close()
        return
        
    freq = get_frequency(word)
    meaning = get_meaning(word)
    conn.execute("INSERT INTO cards (word, frequency_rank, meaning) VALUES (?, ?, ?)", (word, freq, meaning))    

    res = conn.execute("SELECT 1 FROM relatives WHERE word = ?", (word, )).fetchone()
    if res:
        conn.execute("DELETE FROM relatives WHERE word = ?", (word, ))

    cand = get_related(word)
    for new_word in cand:
        res = conn.execute("SELECT 1 FROM relatives WHERE word = ?", (new_word, )).fetchone()
        
        if not res:
            conn.execute("INSERT INTO relatives (word) VALUES (?)", (new_word, ))

    conn.commit()
    conn.close()