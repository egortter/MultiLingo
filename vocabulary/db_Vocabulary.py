import sqlite3 as sq3
import os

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

    conn.commit()
    conn.close()
