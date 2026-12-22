import sys, json
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from cloud_ru import ask


def choose_the_best_headline():
    words = ["movie", "cinema", "theatre", "concert", "party", "leisure time"]

    response = json.loads(ask(f"Сделай упражнение по английскому. Напиши небольшой текст из 30-50 слов,используюя хотя бы 3 слова из {words}. А также предложи несколько похожих возможных заголовков для этого текста, но так, чтобы правильным был только один из них. Верни ответ в формате JSON-файла, где есть следующие ключи: text, translation of the text, words used from the list, headlines (все заголовки в случайном порядке), correct headline (индекс правильного заголовка из списка headlines)"))
    print(response)


def choose_the_correct_statements():
    words = ["teacher", "doctor", "engineer", "designer", "waiter", "driver", "pilot"]
    level = "B2"

    response = json.loads(ask(f"Сделай упражнение по английскому уровня {level}. Напиши небольшой текст из 30-50 слов,используюя хотя бы 3 слова из {words}. Напиши пять утверждений относительно этого текста, чтобы правильными из них были только 2-3. Верни ответ в формате JSON-файла, где есть следующие ключи: text, translation of the text, words used from the list, statements (утверждения в случайном порядке), answere (список, где в каждой позиции записан 1, если соответствующее утверждение из statements верно и 0, если неверно)"))
    print(response)