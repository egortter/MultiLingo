import sqlite3 as sq3

from ai import get_frequency

def init():
    conn = sq3.connect("dictionary.db")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS cards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            word TEXT UNIQUE NOT NULL,
            meaning TEXT,
            frequency_rank REAL,
            easy_factor REAL DEFAULT 2.5    ,
            repetitions INTEGER DEFAULT 0,
            interval INTEGER DEFAULT 0,
            reviewed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            next_due_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    conn.execute("""
        CREATE TABLE IF NOT EXISTS relatives (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            word TEXT UNIQUE NOT NULL,
            frequency_rank REAL
        )
    """)

    basic_word = ["time", "person", "hand", "apple", "banana", "way", "day", "thing", "man", "woman", "world", "life"]

    for word in basic_word:
        have = conn.execute("SELECT 1 FROM relatives WHERE word = (?)", (word, )).fetchone()
        
        if have:
            break
        
        freq = 8
        conn.execute("INSERT OR IGNORE INTO relatives (word, frequency_rank) VALUES (?, ?)", (word, freq))
    
    conn.commit()
    conn.close()
