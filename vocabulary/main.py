from datetime import datetime
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db import init_db, get_connection
from datetime import datetime
from db_Vocabulary import init, get_conn
from ai import get_sentence, get_test, topic
from words import add_word
from repetition import update_word

def get_test_api():
    return get_test()

def update_easy_factor(word, last_res, user_id, type="тут тип игры"):
    update_word(word, last_res, user_id)
    
def get_topic(user_id):
    conn = get_conn()
    
    rows = conn.execute("SELECT word, frequency_rank, easy_factor, next_due_at, reviewed_at FROM cards WHERE user_id = ?", (user_id, )).fetchall()
    
    conn.close()
    
    table_words = "\n".join(str(row) for row in rows)
    
    with get_connection() as conn2:
        rows = conn2.execute(
            "SELECT name, priority FROM interests WHERE user_id = ?",
            (user_id,)
        ).fetchall()
        table_interests = "\n".join(str(row) for row in rows) or "пока пусто"

        rows = conn2.execute(
            "SELECT display, next_review_at, status FROM goals WHERE user_id = ?",
            (user_id,)
        ).fetchall()
        table_goals = "\n".join(str(row) for row in rows) or "пока пусто"
    
    # table_goals = table_interests = "пока пусто"
    
    return topic(table_words, table_goals, table_interests)

def show_table(user_id):
    conn = get_conn()

    rows = conn.execute("SELECT * FROM cards WHERE user_id = ?", (user_id, )).fetchall()
    rows_rel = conn.execute("SELECT * FROM relatives WHERE user_id = ?", (user_id, )).fetchall()
    conn.close()
        
    return {
        "cards": [
            {
                "id": row[0],
                "user_id": row[1],
                "word": row[2],
                "meaning": row[3],
                "translation": row[4],
                "frequency_rank": row[5],
                "easy_factor": row[6],
                "repetitions": row[7],
                "interval": row[8],
                "reviewed_at": row[9],
                "next_due_at": row[10],
            }
            for row in rows
        ],
        "relatives": [
            {
                "id": row[0],
                "user_id": row[1],
                "word": row[2],
                "meaning": row[3],
                "translation": row[4],
                "frequency_rank": row[5],
            }
            for row in rows_rel
        ]
    }

def get_cards(user_id):
    conn = get_conn()

    now = datetime.now().isoformat()

    arr = conn.execute(
        "SELECT word, meaning, translation FROM cards WHERE next_due_at <= ? AND user_id = ?", (now, user_id)
    ).fetchall()

    conn.close()
    
    return [
        {"word": r[0], "meaning": r[1], "translation": r[2]}
        for r in arr
    ]
    
def get_sentence_api(word):
    raw = get_sentence(word)
    
    lines = [l.strip() for l in raw.strip().split("\n") if l.strip()]
    en = lines[0]
    if en and en[0].isdigit():
        en = en.split(".", 1)[1].strip()
            
    ru = lines[1] if len(lines) > 1 else "" 
    
    return {"en": en, "ru": ru}
    
def answer_card(word, level, user_id):
    update_word(word, level, user_id) 

def check_myself(user_id):
    arr = get_cards(user_id)

    for cur in arr:
        sents = get_sentence_api(cur["word"])
        
        print(sents["en"])
        print("Нажимте ENTER для того чтобы увидет перевод!")
        input()
    
        print(sents["ru"])
        print("Введите легкость от 1 до 4!")
        try:
            level = int(input())
        except ValueError:
            level = 3
    
        answer_card(cur["word"], level, user_id)

    print("На сегодня все")
    
def push_new(user_id, n=3):
    conn = get_conn()
    rows = conn.execute(
        "SELECT r.word, r.meaning, r.translation, r.frequency_rank FROM relatives r "
        "LEFT JOIN cards c ON r.word = c.word AND r.user_id = c.user_id "
        "WHERE r.user_id = ? AND c.word IS NULL "
        "ORDER BY r.frequency_rank DESC "
        "LIMIT ?", (user_id, n,)
    ).fetchall()
    conn.close()

    for (word, meaning, translation, freq) in rows:
        add_word(word, user_id, meaning, translation, freq)

def main():
    user_id = 1

    init(user_id)
    init_db()
    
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
        print("Получить тему основываясь на данных пользователя: 0; Проверка себя: 1; Добавить слово: 2; Тест: 3; Мне надоело: 4")
        x = int(input())
    
        if x == 0:
            print(get_topic(user_id))
        elif x == 1:
            check_myself(user_id)
        elif x == 2:
            new_word = input()
    
            add_word(new_word, user_id)
        elif x == 3:
            print(get_test_api())
        elif x == 4:
            return
        else:
            print(show_table(user_id))

if __name__ == "__main__":
    main()
