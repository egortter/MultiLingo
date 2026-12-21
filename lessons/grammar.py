import sys, json
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from cloud_ru import ask


def correct_an_error():
    topic = "past continious"

    response = json.loads(ask(f"Сделай упражнение по английскому. Напиши предложение, в котором допущена ошибка, свзанная с правилами по теме {topic}. Верни ответ в формате JSON-файла, где есть следующие ключи: wrong sentence, correct sentence, translation of the sentence"))


    print("Исправь ошибку в предложении\n")
    print(response["wrong sentence"])
    answer = input("\nВведи исправленный вариант предложения: ")

    feedback = json.loads(ask(f"Пользователю было дано следюущее задание на {topic}: исправить ошибку в предложении {response["wrong sentence"]}. Правильная форма предложения {response["correct sentence"]}. Пользователь ввёл в ответ {answer}. Проверь корректность его ответа и, если он допустил ошибку кратко объясни ему на русском языке правило и его использование в данном предложении. Верни ответ в формате JSON-файла, где есть следующие ключи: result ('correct' - если ответ верный и 'wrong' иначе), explanation (если в result записано 'wrong')"))

    if feedback["result"] == "correct":
        print("Отличная работа!")
    else:
        print(f"Почти у цели! Правильный ответ: {response["correct sentence"]}\n")
        print(feedback["explanation"])


def choose_the_correct():
    topic = "present continious"

    response = json.loads(ask(f"Сделай упражнение по английскому. Напиши предложение, в котором используется тема {topic}. Сделай ещё два варианта этого предложения, но в которых допущена ошибка на данную тему. Верни ответ в формате JSON-файла, где есть следующие ключи: sentences (все три предложения в случайном порядке), translation of the sentence, answer (индекс правильного предложения в sentences)"))

    print(f"Выбери правильный вариант написания предложения '{response["translation of the sentence"]}'\n")
    for i in range(3):
        print(f"{i + 1}. {response["sentences"][i]}")
    answer = int(input("Введите номер ответа: ")) - 1

    if answer != response["answer"]:
        print("Не совсем так. Давай разберём этот момент.\n")
        print(ask(f"Пользователю дано задание по английскому на тему {topic}. Нужно было выбрать правильное написание предложения {response["translation of the sentence"]}. Пользователь выбрал вместо '{response["sentences"][response["answer"]]}' вариант '{response["sentences"][answer]}'.Объясни ему кратко на русском языке правило, используемое в задании и почему его ответ неверный."))
    else:
        print("В точку!")


def put_into_the_correct_form():
    topic = "conditionals"

    response = json.loads(ask(f"Сделай упражнение по английскому. Напиши предложение, в котором используется тема {topic}. Верни ответ в формате JSON-файла, где есть следующие ключи: sentence (должно быть записано с пропуском), words (те, из которых нужно поставить правильную форму), translation of the sentence, correct sentence (без пропуска)"))

    print(f"Поставь слова в правильную форму, чтобы завершить предложение")
    print(f"Предложение: {response['sentence']}")
    print(f"Слова для изменения: {', '.join(response['words'])}")
    answer = input("Введи полное исправленное предложение: ")

    feedback = json.loads(ask(f"Пользователю было дано задание по английскому на тему {topic}. Нужно было поставить слова в правильную форму в предложении: {response["sentence"]}. Слова для изменения: {response["words"]}. Правильное предложение: {response["correct sentence"]}. Пользователь ввёл в ответ: {answer}. Проверь корректность его ответа. Верни ответ в формате JSON-файла, где есть следующие ключи: result ('correct' - если ответ верный и 'wrong' иначе), explanation (если в result записано 'wrong', то краткое объяснение правила на русском языке)"))

    if feedback["result"] == "correct":
        print("Супер!")
    else:
        print(f"Почти! Верный ответ: {response['correct sentence']}\n")
        print(feedback["explanation"])