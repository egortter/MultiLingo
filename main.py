import sqlite3 as sq3
from datetime import datetime, timedelta
import requests

# Запрос    
def ask_qwen(prompt):
    url = "http://localhost:11434/api/generate"
    payload = {
        "model": "qwen3:0.6b",
        "prompt": prompt + " /no_think",
        "stream": False,
        "think": False,
        "options": {"temperature": 0}
    }
    resp = requests.post(url, json=payload, timeout=60)
    return resp.json().get("response", "").strip()

def get_meaning(word):
    prompt = f"Translate the English word '{word}' to Russian. Return only the Russian translation, nothing else."
    return ask_qwen(prompt)

def get_frequency(word):
    prompt = (
        f"Output a single number representing the frequency of use for the English word '{word}' "
        f"on a scale from 0 to 8, where 8 means very common. Return ONLY the number, nothing else."
    )

    ans = ask_qwen(prompt)
    return float(ans.split()[0].strip(".,"))

# создаем БД
def init():
    conn = sq3.connect("dictionary.db")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS cards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            word TEXT UNIQUE NOT NULL,
            meaning TEXT NOT NULL,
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
            word TEXT UNIQUE NOT NULL
        )
    """)

    prompt = (
        f"Write down the 10 most frequently used English words."
        f"Return them as a comma-separated list, nothing else."
    )
    ans = ask_qwen(prompt)
    words = [w.strip().lower() for w in ans.split(",") if w.strip()]
    arr = list(dict.fromkeys(words))

    for word in arr:
        conn.execute("INSERT OR IGNORE INTO relatives (word) VALUES (?)", (word, ))
    
    conn.commit()
    conn.close()


def get_related(word):
    prompt = (
        f"List English words related to '{word}': synonyms, antonyms, and words that often appear together. "
        f"Return them as a comma-separated list, nothing else. Maximum 10 words."
    )
    ans = ask_qwen(prompt)
    words = [w.strip().lower() for w in ans.split(",") if w.strip()]
    return [w for w in dict.fromkeys(words) if w != word.lower()]

# функция для добавления нового слова
def add_word(word):
    conn = sq3.connect("dictionary.db")
    
    res = conn.execute("SELECT 1 FROM cards WHERE word = ?", (word, )).fetchone()

    if res:
        conn.close()
        return
        
    meaning = get_meaning(word)
    freq = get_frequency(word)
    conn.execute("INSERT INTO cards (word, meaning, frequency_rank) VALUES (?, ?, ?)", (word, meaning, freq))    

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

# Меняем слово в dictionary.db

def update_word(word, last_res):
    conn = sq3.connect("dictionary.db")

    row = conn.execute(
        "SELECT frequency_rank, easy_factor, repetitions, interval, next_due_at FROM cards WHERE word = ?", (word, )
    ).fetchone()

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
    
    fr = 1 - (fr / 8) * 0.3 
    inter = max(1, round(inter * fr))

    t = datetime.now().isoformat()
    nxt = (datetime.fromisoformat(t) + timedelta(days = inter)).isoformat()

    conn.execute("UPDATE cards SET easy_factor = ?, repetitions = ?, interval = ?, reviewed_at = ?, next_due_at = ? WHERE word = ?", (ef, rep, inter, t, nxt, word))        
    conn.commit()
    conn.close()

# получить предложение из слова
def get_sentence(word):
    en = ask_qwen(
        f"Write one simple English sentence using the word '{word}'. "
        f"Return ONLY the sentence, nothing else."
    )
    ru = ask_qwen(
        f"Translate this English sentence to Russian: '{en}'. "
        f"Return ONLY the Russian translation, nothing else."
    )
    return en, ru

# проверка знаний
def check_myself():
    conn = sq3.connect("dictionary.db")

    now = datetime.now().isoformat()

    arr = conn.execute(
        "SELECT word, meaning, next_due_at FROM cards WHERE next_due_at <= ? ", (now, )
    ).fetchall()

    conn.close()

    if len(arr) == 0:
        print("Сегодня нету карточек")
        return

    for cur in arr:
        sent = get_sentence(cur[0])
    
        print(sent[0])
        print("Нажимте ENTER для того чтобы увидет перевод!")
        temp = input()

        print(sent[1])
        print("Введите легкость от 1 до 4!")
        level = int(input())
        update_word(cur[0], level)

    print("На сегодня все")

# Показать ползавателю dictionary.db

def show_table():
    conn = sq3.connect("dictionary.db")

    rows = conn.execute("SELECT * FROM cards").fetchall()
    rows_rel = conn.execute("SELECT * FROM relatives").fetchall()
    conn.close()

    for row in rows:
        print(row)

    for row in rows_rel:
        print(row)

def push_new():
    conn = sq3.connect("dictionary.db")
    
    for i in range(3):
        row = conn.execute("SELECT * FROM relatives ORDER BY RANDOM() LIMIT 1").fetchone()
        if not row:
            break
        add_word(row[1])

# взаимодействиие пользователя, пока тупое

def main():
    init()
    
    conn = sq3.connect("dictionary.db")
    today = datetime.now().date().isoformat()
    
    count = conn.execute(
        "SELECT COUNT(*) FROM cards WHERE DATE(reviewed_at) = ?",
        (today,)
    ).fetchone()[0]
    
    conn.close()
    
    if (count < 3):
        push_new()

    while True:
        print("Проверка себя: 1; Добавить слово: 2")
        x = int(input())
    
        if x == 1:
            check_myself()
        elif x == 2:
            new_word = input()
    
            add_word(new_word)
        else:
            show_table()

if __name__ == "__main__":
    main()
