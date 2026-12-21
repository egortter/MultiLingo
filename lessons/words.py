import sys, json
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from cloud_ru import ask


def choose_the_correct_word():
    word = "adventure"
    category_of_words = "слов уровня A2"

    response = json.loads(ask(f"Сделай упражнение по английскому. Напиши предложение со словом {word}. Выбери из {category_of_words} два таких, которые ученик мог бы ошыбочно вставить в предложение вместо целевого, но так, чтобы они точно не подходили. Верни ответ в формате JSON-файла, где есть следующие ключи: sentence (должно быть записано с пропуском), translation of the sentence, words (список из правильного слова и двух неправильных, записанных в случайном порядке), meanings (перевод каждого слова, с в том же порядке, что и в words), answer (индекс парвильного слова в списке words)"))

    print("Выбери правильное слово на место пропуска\n")
    print(response["sentence"])
    print(f"1. {response["words"][0]}\n2. {response["words"][1]}\n3. {response["words"][2]}\n")
    answer = int(input("Введите номер ответа: ")) - 1

    if answer != response["answer"]:
        print("Почти верно!")
        print(response["translation"])
        for word, meaning in zip(response["words"], response["meanings"]):
            print(f"{word} - {meaning}")
    else:
        print("Правильно!")


def find_the_odd_word():
    topic = "traveling"
    learned_words = ["family", "kitchen", "luggage", "arrival", "holiday", "bookstore", "suitcase", "hotel", "souvenir", "cat"]

    response = json.loads(ask(f"Сделай упражнение по английскому. Выбери из {learned_words} три таких, которые связаны с темой {topic} и одно, которое с ней не связанно. Верни ответ в формате JSON-файла, где есть следующие ключи: words (список слов в случайном порядке), translation (перевод каждого слова, с в том же порядке, что и в words), answer (индекс лишнего слова)"))

    print("Выбери лишнее слово\n")
    for i in range(4):
        print(f"{i + 1}. {response["words"][i]}")
    answer = int(input("\nВведите номер ответа: ")) - 1

    if answer != response["answer"]:
        print("Не совсем.")
        print(f"Эти слова относятся к теме {topic}")
        for i in range(4):
            if i != response["answer"]:
                print(f"{response["words"][i]} - {response["translation"][i]}")
        print(f"\nЛишнее слово:\n{response["words"][response["answer"]]} - {response["translation"][response["answer"]]}")
    else:
        print("Молодец! Всё верно!")


def make_pairs():
    # words = "слова уровня B1"
    words = ["family", "kitchen", "luggage", "arrival", "holiday", "bookstore", "suitcase", "hotel", "souvenir", "cat"]

    response = json.loads(ask(f"Сделай упражнение по английскому. Выбери из {words} любые пять вместе с их переводом. Верни ответ в формате JSON-файла, где есть следующие ключи: words (список слов в случайном порядке), translation (перевод каждого слова в случайном порядке, не связанном с words), answer (список индексов (начиная с 0), где для каждой позиции из words указан индекс правильного перевода из translation)"))

    print("Сопоставь слова и их перевод\n")
    print("Слова:")
    for i in range(4):
        print(f"{i + 1}. {response["words"][i]}")
    print("\nПереводы:")
    for i in range(4):
        print(f"{i + 1}. {response["translation"][i]}")


def enter_a_word():
    word = "business"
    meaning = "бизнес, дело"

    print("Переведи слово на английский\n")
    answer = input(f"\n{word}: ")