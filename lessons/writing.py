import sys, json
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from cloud_ru import ask


def translation_task():
    word = "destination"

    response = json.loads(ask(f"Сделай упражнение по английскому. Напиши предложение, использующее слово {word} и его перевод. Нужно, чтобы при переводе предложения с русского на английский пользователь точно использовал данное слово. Верни ответ в формате JSON-файла, где есть следующие ключи: sentence, translation"))
    print(response)


def write_short_text():
    topic = "hobby"

    response = json.loads(ask(f"Сделай упражнение по английскому. Напиши вопрос на английском по теме {topic}, чтобы пользователь мог ответить на него в 20-40 слов. Верни ответ в формате JSON-файла, где есть следующие ключи: question (только вопрос, без дополнительных требований по оформлению вопроса)"))
    print(response)