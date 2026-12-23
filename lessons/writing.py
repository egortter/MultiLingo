import json
from cloud_ru import ask


def translate_sentence(level: str, topic: str) -> dict | None:
    """Упражнение: перевести предложение на английский."""
    prompt = f"""
    Сделай упражнение по английскому для уровня {level}.
    Тема: {topic}.
    
    Напиши предложение на русском языке, связанное с темой "{topic}".
    
    Верни JSON:
    {{
      "russian_sentence": "предложение на русском",
      "correct_english": "правильный перевод на английский",
    }}
    """
    try:
        data = json.loads(ask(prompt))
        data["item_type"] = "topic"
        data["item_key"] = topic
        return {"type": "translate_sentence", "data": data}
    except json.JSONDecodeError:
        return None


def write_about_topic(level: str, topic: str, goal: str) -> dict | None:
    """Упражнение: написать короткий текст по теме."""
    prompt = f"""
    Сделай упражнение по английскому для уровня {level}.
    Тема: {topic}.
    Цель пользователя: {goal}.
    
    Придумай задание: написать 20-40 слов на тему "{topic}".
    
    Верни JSON:
    {{
      "task": "описание задания на русском",
      "example_text": "пример текста на английском (20-40 слов)",
    }}
    """
    try:
        data = json.loads(ask(prompt))
        data["item_type"] = "topic"
        data["item_key"] = topic
        return {"type": "write_about_topic", "data": data}
    except json.JSONDecodeError:
        return None