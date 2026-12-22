from cloud_ru import ask
import json

def get_test():
    prompt = """Создай тест уровня английского по шкале CEFR (A1–C1), ровно 40 вопросов.

Требования к содержанию:
- 5 частей по уровню: A1 — вопросы 1–8, A2 — 9–16, B1 — 17–26, B2 — 27–35, C1 — 36–40.
- Каждый вопрос: одно предложение с пропуском и ровно 3 варианта ответа, помеченных буквами A, B, C. Только один правильный.
- Тема каждого вопроса должна соответствовать своему уровню CEFR (грамматика и лексика ступени). Не дублируй один и тот же тип конструкции внутри части.
- Никакого русского текста внутри вопросов и вариантов — только английский.

Формат вывода — строго JSON, без markdown-разметки вокруг, без пояснений до или после:
- Вывод начинается с символа «[» и заканчивается «]». Ничего вне JSON.
- Массив из 40 объектов. Порядок объектов = порядок вопросов (id 1 → 40).
- У каждого объекта поля ровно:
  "id"          — целое число от 1 до 40;
  "level"       — строка: "A1", "A2", "B1", "B2" или "C1" (по части, в которой вопрос);
  "question"    — строка, сам вопрос с пропуском «___»;
  "options"     — объект {"A": строка, "B": строка, "C": строка};
  "correct"     — одна буква: "A", "B" или "C";
  "answer"      — строка, текст правильного варианта (совпадает с options[correct]).
- Запрещены поля кроме перечисленных. Запрещены комментарии внутри JSON.

Дополнительно (это текст вне JSON не выводи, но соблюдай):
- В части B1 вопрос про «I ___ to London three times this year»: правильный ответ "have been" (C), а не "have gone".
- В части A2 вопрос «I think it ___ rain tomorrow»: правильный ответ "will" (B).
- Убедись, что correct и answer согласованы для каждого вопроса; ответ «угадываемый» по совпадению текста, а не по букве.

Не добавляй инструкцию по прохождению, шкалу оценки и заголовки — только сам JSON."""

    raw = ask(prompt)
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return []  # или {"error": "bad json"}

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

