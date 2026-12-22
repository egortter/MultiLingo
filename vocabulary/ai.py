from cloud_ru import ask
import json

def get_everything(word):
    prompt = f"""Для английского слова {word!r} верни JSON-объект с тремя полями:
- "meaning": значение на английском простыми словами (одна строка)
- "frequency": целое число от 0 до 100, где 100 — очень частое слово, 0 — очень редкое
- "translation": перевод на русский в самом популярном значении (одно слово или короткая фраза)

Верни ТОЛЬКО JSON, без пояснений и без markdown-обёртки. Пример:
{{"meaning": "a female parent", "frequency": 85, "translation": "мама"}}"""
    
    raw = ask(prompt)
    
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    
    try:
        data = json.loads(raw)
        return {
            "meaning": data.get("meaning", ""),
            "frequency": float(data.get("frequency", 0)),
            "translation": data.get("translation", ""),
        }
    except (json.JSONDecodeError, ValueError):
        return {"meaning": "-", "frequency": 0.0, "translation": "-"}

def get_frequency(word):
    ans = ask(f"Оцени целым числом простоту слова {word!r} от 0 до 100 где 100 означает очень просто, 0 очень сложно. Выведи это число и ничего более")

    try:
        return float(ans.split()[0].strip(".,"))
    except (ValueError, IndexError):
        return 0.0
    
def translate(word):
    ans = ask(f"Переведи английское слово {word!r} на русский в самом популярном значении. Верни только перевод, ничего больше.")
    return ans.strip()

def get_meaning(word):
    ans = ask(f"Напиши значение английского слова {word!r} на английском языке простыми словами.")
    return ans

def get_sentence(word, translation="самом популярном"):
    ans = ask(f"Напиши только одно простое предложение со словом {word!r} в значение {translation!r} и в следующей строке перевод, ничего кроме этого писать не надо")
    
    return ans

def topic(table_words, table_goals, table_interests):
    prompt = f"""Ты — преподаватель английского. Помоги выбрать следующую тему для изучения.
    Вот слова пользователя (word, frequency_rank, easy_factor, next_due_at, reviewed_at):{table_words}
    Вот интересы пользователя (name, priority): {table_interests}
    Вот цели/темы пользователя (display, next_review_at, status): {table_goals}

    Правила:
    1. Учитывай интересы (чем выше priority, тем важнее).
    2. Учитывай слова, которые часто забываются (низкий easy_factor) и слова, у которых next_due_at уже прошёл.
    3. Учитывай цели со статусом 'needs_review' и 'learning'.
    4. Не выбирай тему, которая уже 'mastered'.
    5. Если данных мало — предложи одну базовую тему.
    
    В качестве ответа выведи в одной строке тему и больше ничего
    """
    
    return ask(prompt)

