"""Автоматически из vocabulary/main.py. Обновляется через ops/export_placement.py."""
from datetime import datetime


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


def bind(get_connection):
    """На сайте соединением управляет API аккаунтов."""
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

    return update_level_after_test
