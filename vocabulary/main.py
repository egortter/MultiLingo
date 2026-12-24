from datetime import datetime
import sys
import os
import json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db import init_db, get_connection
from datetime import datetime
from db_Vocabulary import init, get_conn
from ai import get_sentence, get_test, topic, words, get_frequency
from words import add_word
from repetition import update_word

def get_test_api():
    return [ {
"id": 1, "level": "A1", "question": "I ___ from Spain.", "options": {
"A": "am", "B": "is", "C": "are" }, "correct": "A", "answer": "am" }, {
"id": 2, "level": "A1", "question": "___ name is Anna. I'm a teacher.", "options": {
"A": "My", "B": "Mine", "C": "Me" }, "correct": "A", "answer": "My" }, {
"id": 3, "level": "A1", "question": "We ___ a cat and two dogs.", "options": {
"A": "has", "B": "have", "C": "haves" }, "correct": "B", "answer": "have" }, {
"id": 4, "level": "A1", "question": "He ___ to work by bus every day.", "options": {
"A": "go", "B": "goes", "C": "going" }, "correct": "B", "answer": "goes" }, {
"id": 5, "level": "A1", "question": "— ___ you like coffee? — Yes, I do.", "options": {
"A": "Do", "B": "Are", "C": "Does" }, "correct": "A", "answer": "Do" }, {
"id": 6, "level": "A1", "question": "There ___ two books on the table.", "options": {
"A": "is", "B": "are", "C": "am" }, "correct": "B", "answer": "are" }, {
"id": 7, "level": "A1", "question": "She ___ a doctor.", "options": {
"A": "is", "B": "are", "C": "am" }, "correct": "A", "answer": "is" }, {
"id": 8, "level": "A1", "question": "What's ___? — It's a pen.", "options": {
"A": "this", "B": "these", "C": "those" }, "correct": "A", "answer": "this" }, {
"id": 9, "level": "A2", "question": "Yesterday I ___ to the cinema.", "options": {
"A": "go", "B": "went", "C": "gone" }, "correct": "B", "answer": "went" }, {
"id": 10, "level": "A2", "question": "Look! The baby ___ .", "options": {
"A": "sleeps", "B": "slept", "C": "is sleeping" }, "correct": "C", "answer": "is sleeping" }, {
"id": 11, "level": "A2", "question": "I think it ___ rain tomorrow.", "options": {
"A": "is going", "B": "will", "C": "going to" }, "correct": "B", "answer": "will" }, {
"id": 12, "level": "A2", "question": "She ___ TV when I called.", "options": {
"A": "watched", "B": "was watching", "C": "watches" }, "correct": "B", "answer": "was watching" }, {
"id": 13, "level": "A2", "question": "I stayed at home ___ it was raining.", "options": {
"A": "but", "B": "because", "C": "so" }, "correct": "B", "answer": "because" }, {
"id": 14, "level": "A2", "question": "The picture is ___ the wall.", "options": {
"A": "in", "B": "on", "C": "at" }, "correct": "B", "answer": "on" }, {
"id": 15, "level": "A2", "question": "There isn't ___ milk in the fridge.", "options": {
"A": "some", "B": "any", "C": "many" }, "correct": "B", "answer": "any" }, {
"id": 16, "level": "A2", "question": "Can you ___ me the salt, please?", "options": {
"A": "give", "B": "to give", "C": "giving" }, "correct": "A", "answer": "give" }, {
"id": 17, "level": "B1", "question": "I ___ this book since Monday. (still reading)", "options": {
"A": "read", "B": "have been reading", "C": "was reading" }, "correct": "B", "answer": "have been reading" }, {
"id": 18, "level": "B1", "question": "If I ___ rich, I would travel the world.", "options": {
"A": "am", "B": "were", "C": "will be" }, "correct": "B", "answer": "were" }, {
"id": 19, "level": "B1", "question": "The letter ___ by the secretary yesterday.", "options": {
"A": "was written", "B": "wrote", "C": "has written" }, "correct": "A", "answer": "was written" }, {
"id": 20, "level": "B1", "question": "You ___ drive so fast — it's dangerous.", "options": {
"A": "must", "B": "shouldn't", "C": "have to" }, "correct": "B", "answer": "shouldn't" }, {
"id": 21, "level": "B1", "question": "This film is ___ than the one we saw last week.", "options": {
"A": "more interesting", "B": "most interesting", "C": "interesting" }, "correct": "A", "answer": "more interesting" }, {
"id": 22, "level": "B1", "question": "I ___ to London three times this year.", "options": {
"A": "went", "B": "have gone", "C": "have been" }, "correct": "C", "answer": "have been" }, {
"id": 23, "level": "B1", "question": "He asked me where I ___ .", "options": {
"A": "live", "B": "lived", "C": "do live" }, "correct": "B", "answer": "lived" }, {
"id": 24, "level": "B1", "question": "By the time we arrived, the film ___ .", "options": {
"A": "started", "B": "had started", "C": "has started" }, "correct": "B", "answer": "had started" }, {
"id": 25, "level": "B1", "question": "I'm looking forward ___ you.", "options": {
"A": "to see", "B": "to seeing", "C": "see" }, "correct": "B", "answer": "to seeing" }, {
"id": 26, "level": "B1", "question": "If she ___ earlier, she wouldn't have missed the train.", "options": {
"A": "left", "B": "had left", "C": "leaves" }, "correct": "B", "answer": "had left" }, {
"id": 27, "level": "B2", "question": "Had I known about the meeting, I ___ .", "options": {
"A": "would come", "B": "would have come", "C": "came" }, "correct": "B", "answer": "would have come" }, {
"id": 28, "level": "B2", "question": "The report is believed ___ accurate.", "options": {
"A": "being", "B": "to be", "C": "be" }, "correct": "B", "answer": "to be" }, {
"id": 29, "level": "B2", "question": "Not only ___ late, but he also forgot the documents.", "options": {
"A": "he arrived", "B": "did he arrive", "C": "arrived he" }, "correct": "B", "answer": "did he arrive" }, {
"id": 30, "level": "B2", "question": "I regret ___ him the truth — it hurt him.", "options": {
"A": "to tell", "B": "telling", "C": "tell" }, "correct": "B", "answer": "telling" }, {
"id": 31, "level": "B2", "question": "She suggested ___ the meeting to Monday.", "options": {
"A": "to move", "B": "moving", "C": "move" }, "correct": "B", "answer": "moving" }, {
"id": 32, "level": "B2", "question": "The more you practise, ___ you get.", "options": {
"A": "the better", "B": "better", "C": "the best" }, "correct": "A", "answer": "the better" }, {
"id": 33, "level": "B2", "question": "He denied ___ the money.", "options": {
"A": "to take", "B": "taking", "C": "take" }, "correct": "B", "answer": "taking" }, {
"id": 34, "level": "B2", "question": "It's high time you ___ a job.", "options": {
"A": "find", "B": "found", "C": "have found" }, "correct": "B", "answer": "found" }, {
"id": 35, "level": "B2", "question": "I'd rather you ___ anyone about this.", "options": {
"A": "don't tell", "B": "didn't tell", "C": "won't tell" }, "correct": "B", "answer": "didn't tell" }, {
"id": 36, "level": "C1", "question": "Little ___ that the decision had already been made.", "options": {
"A": "did they know", "B": "they knew", "C": "they did know" }, "correct": "A", "answer": "did they know" }, {
"id": 37, "level": "C1", "question": "The project is ___ of being cancelled after the budget cuts.", "options": {
"A": "on the verge", "B": "in the verge", "C": "at verge" }, "correct": "A", "answer": "on the verge" }, {
"id": 38, "level": "C1", "question": "He spoke with such ___ that nobody dared to interrupt.", "options": {
"A": "conviction", "B": "convince", "C": "convincingness" }, "correct": "A", "answer": "conviction" }, {
"id": 39, "level": "C1", "question": "Were the company to relocate, we ___ reconsider our position.", "options": {
"A": "would have to", "B": "will have to", "C": "had to" }, "correct": "A", "answer": "would have to" }, {
"id": 40, "level": "C1", "question": "The findings are ___ with earlier research on the same cohort.", "options": {
"A": "consistent", "B": "consisting", "C": "constancy" }, "correct": "A", "answer": "consistent" } ]
    
    # return get_test()

def update_level_after_test(user_id, answers):
    # answers: "id", "correct", "answer"
    
    test = get_test_api() 
    by_level = {}

    for q in test:
        lvl = q["level"]
        by_level.setdefault(lvl, {"total": 0, "correct": 0})
        by_level[lvl]["total"] += 1

        user_ans = next((a["answer"] for a in answers if a["id"] == q["id"]), None)
        if user_ans == q["correct"]:
            by_level[lvl]["correct"] += 1

    level = "A1"
    for lvl in ["A1", "A2", "B1", "B2", "C1"]:
        if lvl in by_level:
            correct = by_level[lvl]["correct"]
            total = by_level[lvl]["total"]
            if total > 0 and correct / total >= 0.6:
                level = lvl
            else:
                break

    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET english_level = ?, updated_at = ? WHERE id = ?",
            (level, datetime.now().isoformat(), user_id)
        )

    return level, by_level

def update_easy_factor(word, last_res, user_id, type="тут тип игры"):
    update_word(word, last_res, user_id)
    
def get_level_api(word):
    freq = get_frequency(word)
    
    if freq >= 70:
        return "A1"
    if freq >= 50:
        return "A2"
    if freq >= 30:
        return "B1"
    if freq >= 20:
        return "B2"
    if freq >= 10:
        return "C1"
    
    return "C2"
    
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
        
        rows = conn2.execute(
            "SELECT english_level, learning_goal FROM users WHERE id = ?",
            (user_id,)
        ).fetchall()
        
        table_info = "\n".join(str(row) for row in rows) or "пока пусто"
    
    # table_goals = table_interests = "пока пусто"
    
    return topic(table_words, table_goals, table_interests, table_info)

def show_table(user_id):
    conn = get_conn()

    rows = conn.execute("SELECT * FROM cards WHERE user_id = ? AND easy_factor < 1e9", (user_id, )).fetchall()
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
    
def delete_cards_api(user_id, word):
    conn = get_conn()
    
    conn.execute(
        "DELETE FROM relatives WHERE user_id = ? AND word = ?",
        (user_id, word)
    )
        
    conn.execute("UPDATE cards SET easy_factor = ?, next_due_at = ?, WHERE word = ? AND user_id = ?", (1e9, "9999-12-31T23:59:59", word, user_id))        
        
    conn.commit()
    conn.close()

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
        print(get_level_api(cur["word"]))
        print("Введите легкость от 1 до 4!")
        try:
            level = int(input())
        except ValueError:
            level = 3
    
        answer_card(cur["word"], level, user_id)

    print("На сегодня все")
    
def push_new(user_id, n=1):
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

def get_words(user_id):    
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
        
        rows = conn2.execute(
            "SELECT english_level, learning_goal FROM users WHERE id = ?",
            (user_id,)
        ).fetchall()
        
        table_info = "\n".join(str(row) for row in rows) or "пока пусто"   
        
    return words(table_goals, table_interests, table_info) 

def main():
    user_id = 1

    init_db()
    init(user_id)
    
    conn = get_conn()
    today = datetime.now().date().isoformat()
    
    row = conn.execute(
        "SELECT 1 FROM relatives WHERE user_id = ? LIMIT 1",
        (user_id,)
    ).fetchone()
    
    if not row:
        arr = get_words(user_id)
        
        if isinstance(arr, str):
            raw = arr.strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
                raw = raw.strip()
            arr = json.loads(raw)

        for item in arr:
            word, translation, meaning, freq = item
            conn.execute(
                "INSERT OR IGNORE INTO relatives "
                "(user_id, word, translation, meaning, frequency_rank) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, word, translation, meaning, freq)
            )
            
        conn.commit()
    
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
