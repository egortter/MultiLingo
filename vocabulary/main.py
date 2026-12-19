import sqlite3 as sq3
from datetime import datetime
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime
from db import init
from ai import get_sentence
from words import add_word
from repetition import update_word

def show_table():
    conn = sq3.connect("dictionary.db")

    rows = conn.execute("SELECT * FROM cards").fetchall()
    rows_rel = conn.execute("SELECT * FROM relatives").fetchall()
    conn.close()

    for row in rows:
        print(row)

    for row in rows_rel:
        print(row)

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
    
def push_new(n=3):
    conn = sq3.connect("dictionary.db")
    rows = conn.execute(
        "SELECT r.word FROM relatives r "
        "LEFT JOIN cards c ON r.word = c.word "
        "WHERE c.word IS NULL "
        "ORDER BY r.frequency_rank DESC "
        "LIMIT ?", (n,)
    ).fetchall()
    conn.close()

    for (word,) in rows:
        add_word(word)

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
