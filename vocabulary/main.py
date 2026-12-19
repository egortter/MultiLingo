import sqlite3 as sq3
from datetime import datetime, timedelta
import requests
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cloud_ru import ask

# Запрос    

def get_frequency(word):
    ans = ask(f"Оцени простоту слова {word!r} от 0 до 8 где 8 означает очень просто, а 0 очень сложно. Выведи это число и ничего более")

    try:
        return float(ans.split()[0].strip(".,"))
    except (ValueError, IndexError):
        return 0.0
    
def get_meaning(word):
    ans = ask(f"Переведи английское слово {word!r} на русский в самом популярном значении. Верни только перевод, ничего больше.")
    return ans.strip()

# создаем БД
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
            word TEXT UNIQUE NOT NULL
        )
    """)

    basic_word = ["time", "person", "hand", "apple", "banana", "way", "day", "thing", "man", "woman", "world", "life"]

    for word in basic_word:
        conn.execute("INSERT OR IGNORE INTO relatives (word) VALUES (?)", (word, ))
    
    conn.commit()
    conn.close()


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
    ans = ask(f"Напиши только одно простое предложение со словом {word!r} и в следующей строке его перевод, ничего кроме этого писать не надо")
    
    return ans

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
        raw = get_sentence(cur[0])
    
        lines = [l.strip() for l in raw.strip().split("\n") if l.strip()]
        en = lines[0]
        if en and en[0].isdigit():
            en = en.split(".", 1)[1].strip()
            
        ru = lines[1] if len(lines) > 1 else ""  
        print(en)
        print("Нажимте ENTER для того чтобы увидет перевод!")
        temp = input()
    
        print(ru)
        print("Введите легкость от 1 до 4!")
        try:
            level = int(input())
        except ValueError:
            level = 3
    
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

def push_new(n=3):
    conn = sq3.connect("dictionary.db")
    rows = conn.execute(
        "SELECT r.word FROM relatives r "
        "LEFT JOIN cards c ON r.word = c.word "
        "WHERE c.word IS NULL "
        "ORDER BY RANDOM() LIMIT ?", (n,)
    ).fetchall()
    conn.close()

    for (word,) in rows:
        add_word(word)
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
        print("Проверка себя: 1; Добавить слово: 2; Мне надоело: 3")
        x = int(input())
    
        if x == 1:
            check_myself()
        elif x == 2:
            new_word = input()
    
            add_word(new_word)
        elif x == 3:
            return
        else:
            show_table()

if __name__ == "__main__":
    main()
