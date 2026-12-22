import sqlite3 as sq3
import os

from ai import get_everything

def get_conn():
    return sq3.connect(os.path.join(os.path.dirname(os.path.abspath(__file__)), "dictionary.db"))

def init(user_id):
    conn = get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS cards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            word TEXT NOT NULL,
            meaning TEXT,
            translation TEXT,
            frequency_rank INTEGER NOT NULL,
            easy_factor REAL DEFAULT 2.5,
            repetitions INTEGER DEFAULT 0,
            interval INTEGER DEFAULT 0,
            reviewed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            next_due_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    conn.execute("""
        CREATE TABLE IF NOT EXISTS relatives (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, 
            word TEXT NOT NULL,
            meaning TEXT,
            translation TEXT,
            frequency_rank INEGER NOT NULL
        )
    """)

    basic_word = ["apple"]

    for word in basic_word:
        have = conn.execute("SELECT 1 FROM relatives WHERE word = ? AND user_id = ?", (word, user_id)).fetchone()
        
        if have:
            continue
        
        info = get_everything(word)
            
        freq = info["frequency"]
        meaning = info["meaning"]
        translation = info["translation"]
        
        conn.execute("INSERT OR IGNORE INTO relatives (user_id, word, translation, meaning, frequency_rank) VALUES (?, ?, ?, ?, ?)", (user_id, word, translation, meaning, freq))
    
    conn.commit()
    conn.close()
