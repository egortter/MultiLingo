from datetime import datetime
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime
from db import init, get_conn
from ai import get_sentence
from words import add_word
from repetition import update_word, get_topic

def show_table(user_id):
    conn = get_conn()

    rows = conn.execute("SELECT * FROM cards WHERE user_id = ?", (user_id, )).fetchall()
    rows_rel = conn.execute("SELECT * FROM relatives WHERE user_id = ?", (user_id, )).fetchall()
    conn.close()

    for row in rows:
        print(row)

    for row in rows_rel:
        print(row)

def check_myself(user_id):
    conn = get_conn()

    now = datetime.now().isoformat()

    arr = conn.execute(
        "SELECT word, meaning, next_due_at FROM cards WHERE next_due_at <= ? AND user_id = ?", (now, user_id)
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
        input()
    
        print(ru)
        print("Введите легкость от 1 до 4!")
        try:
            level = int(input())
        except ValueError:
            level = 3
    
        update_word(cur[0], level, user_id)

    print("На сегодня все")
    
def push_new(user_id, n=3):
    conn = get_conn()
    rows = conn.execute(
        "SELECT r.word FROM relatives r "
        "LEFT JOIN cards c ON r.word = c.word AND r.user_id = c.user_id "
        "WHERE r.user_id = ? AND c.word IS NULL "
        "ORDER BY r.frequency_rank DESC "
        "LIMIT ?", (user_id, n,)
    ).fetchall()
    conn.close()

    for (word,) in rows:
        add_word(word, user_id)

def main():
    user_id = 1

    init(user_id)
    
    conn = get_conn()
    today = datetime.now().date().isoformat()
    
    count = conn.execute(
        "SELECT COUNT(*) FROM cards WHERE DATE(reviewed_at) = ? AND user_id = ?",
        (today, user_id)
    ).fetchone()[0]
    
    conn.close()
    
    if (count < 3):
        push_new(user_id)

    while True:
        print("Получить тему основываясь на данных пользователя: 0; Проверка себя: 1; Добавить слово: 2; Мне надоело: 3")
        x = int(input())
    
        if x == 0:
            print(get_topic(user_id))
        elif x == 1:
            check_myself(user_id)
        elif x == 2:
            new_word = input()
    
            add_word(new_word, user_id)
        elif x == 3:
            return
        else:
            show_table(user_id)

if __name__ == "__main__":
    main()
