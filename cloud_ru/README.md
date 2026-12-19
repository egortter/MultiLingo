# GigaChat для MultiLingo

Нужен Python 3.9 или новее. Устанавливать библиотеки и скачивать модель не нужно.
Открой терминал в корне MultiLingo, рядом с `main.py`. В Windows вместо `python3` можно писать `py`.

## Первый запуск

1. Попробуй готовое задание без интернета и ключа.

   ```bash
   python3 -m cloud_ru --demo
   ```

   Увидишь вопрос **How do I get ___ the station?** и разбор трёх вариантов ответа.

2. Проверь текущие цены в открытом каталоге Cloud.ru. Ключ пока не нужен.

   ```bash
   python3 -m cloud_ru --price
   ```

3. Запроси у модели три предложения со словом *station*.

   ```bash
   python3 -m cloud_ru
   ```

   Вставь **Key Secret** в терминал и нажми Enter. Символы не отображаются. Если ключа ещё нет, в Cloud.ru открой **AI Factory → Foundation Models → API-ключи → Создать ключ**, выбери тип «Сервисный». Нужен доступ к `GigaChat/GigaChat-4-708B-A41`. [Инструкция Cloud.ru](https://cloud.ru/docs/foundation-models/ug/topics/quickstart).

Ключ вводится для одного запуска. Не отправляй его в чат и не добавляй в Git, HTML или JavaScript. Для разработки на своём ноутбуке используй собственный ключ. Текст запроса уходит в облако, поэтому пробуй примеры на вымышленных данных.

## Выбери пример

```bash
python3 -m cloud_ru --example exercise
python3 -m cloud_ru --prompt "Объясни разницу между say и tell на уровне A2"
```

Вместо `exercise` можно подставить любое имя из первого столбца. Запросы лежат в [examples.py](examples.py).

| Имя | Вызов в Python | Что получишь |
| --- | --- | --- |
| `translate` | `translate("ticket", "I bought a train ticket.")` | Перевод по контексту |
| `related` | `related("cold", "The water is cold.")` | Синонимы, антонимы и сочетания |
| `sentences` | `sentences("station", "A2")` | Три предложения с переводом |
| `exercise` | `exercise("At a café", ["tea", "cup"])` | Задание с вариантами и объяснениями |
| `feedback` | `feedback("She go to school.")` | Исправление и объяснение ошибки |
| `speaking` | `speaking("At the airport")` | Текст первой реплики и вопроса для диалога |
| `clue` | `clue("cat")` | Подсказка на английском для змейки |
| `next` | `next_topic(["music"], ["past simple"])` | Предложение следующей темы |

Для частотности слова нужны подсчёты по корпусу текстов. Ответ модели для этого ненадёжен.

## Как вызвать из своего кода

Для пробы создай файл рядом с `main.py` и запусти его в терминале.

```python
import os
from getpass import getpass
from cloud_ru import ask
from cloud_ru.examples import translate

os.environ["CLOUD_RU_API_KEY"] = getpass("Key Secret Cloud.ru: ")
print(ask("Придумай короткую загадку на английском про поезд."))
print(translate("train", "I train every day."))
```

В `main.py` можно импортировать `from cloud_ru import ask` и в функции `get_meaning` заменить один вызов на `return ask(prompt)`. Остальные функции продолжат работать как раньше.

Для FastAPI задай `CLOUD_RU_API_KEY` в окружении серверного процесса до запуска. В обработчике достаточно вызвать `ask(prompt)`. Функция синхронная, подходит для обычного `def`. При проблеме с ключом, сетью или ценой она выбросит `cloud_ru.CloudError`. Файлы `.env` автоматически не читаются.

## Проверка ответа без повторной генерации

```python
from cloud_ru.examples import SAMPLE, check_answer, exercise

task = SAMPLE  # Без сети. С ключом можно взять exercise("Travel", ["station"]).
print(task["question"])
print(*task["choices"])
correct, explanation = check_answer(task, "at")
print(correct, explanation)
```

Сохрани задание целиком на стороне Python. В браузер передавай только `question` и `choices`. После выбора верни результат `check_answer`. Для нового задания `exercise` проверяет структуру ответа, но модель может ошибиться в английском.

## Цена и проверка кода

[Клиент](client.py) перед каждой генерацией проверяет в [каталоге](https://foundation-models.api.cloud.ru/v1/models) цену входных и выходных токенов. Если хотя бы одна цена не равна нулю или данные недоступны, запрос на генерацию отменяется. Автоматического переключения на другие модели нет. Условия проекта и тарифы могут измениться. Перед публичным запуском проверь [условия Preview](https://cloud.ru/documents/special-terms/preview).

Тесты работают без сети и ключа.

```bash
python3 -m unittest cloud_ru.test_cloud -v
```
