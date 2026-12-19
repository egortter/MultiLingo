# MultiLingo · как страница вызывает Python

Здесь можно пройти одно задание и увидеть данные, которые ушли в Python и вернулись в браузер. Достаточно запустить один процесс на своём ноутбуке. Всё учебное приложение находится в `web_demo`, основной `main.py` ему не нужен.

## Запуск

Распакуй папку. В терминале перейди в `web_demo`, рядом с `app.py`. Нужен Python 3.9 или новее. Используй отдельное окружение, команды установки нужны один раз.

**Windows, PowerShell**

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

**macOS или Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Пока Python запущен, открой [урок](http://127.0.0.1:8000/lesson.html). Для повторного запуска достаточно последней команды. Остановка — Ctrl+C. При открытии HTML с диска запросы к API не работают.

## Проверь за две минуты

1. Раскрой «Как это работает» под заданием. В ответе на `GET /api/lesson` есть вопрос и варианты. Правильный вариант известен только Python.
2. Выбери первый вариант и нажми «Проверить». Браузер отправит `POST /api/attempts` с телом `{"exercise_id":1,"answer":"a"}`. Посмотри, откуда взялось объяснение ошибки.
3. Выбери второй вариант. После верного ответа открой «Мой курс» и пройди задание ещё раз верно. Увидишь 3 попытки, 2 верных ответа и 1 решённое задание.
4. Открой тот же адрес в приватном окне. Там будет другой учебный профиль с нулевым прогрессом.
5. Попробуй изменить текст вопроса в [parts/course.py](parts/course.py), перезапусти Python и обнови страницу. Вёрстку для этого менять не нужно.

## Как подключить собственный код

На примере урока цепочка выглядит так.

1. [Страница](static/lesson.html) содержит форму `#exercise`. [lesson.js](static/src/lesson.js) берёт выбранный вариант и через [api.js](static/src/api.js) отправляет JSON.
2. В [app.py](app.py) функция `submit()` определяет ученика по сеансу. Она вызывает `course.check_answer(user_id, exercise_id, answer)`.
3. Функция проверки возвращает словарь, например `{"correct": False, "feedback": "Это вопрос о цене билета."}`. Возвращай данные через `return`. Вывод `print()` останется в терминале.
4. API передаёт результат в `data.save_attempt(user_id, exercise_id, is_correct)` и запрашивает `data.get_progress(user_id)`. JavaScript получает общий ответ и обновляет текст под заданием.

Каждый участник работает со своими функциями Python. Чтобы их подключить, договоритесь о названиях аргументов и полей результата. Затем замените пример в своей функции из `parts/` вызовом рабочего модуля. Если его формат отличается, преобразуйте результат в этом же месте. Так сохранятся адреса API и разметка страницы.

| Часть | Функции в `parts/` | Адреса FastAPI | Файлы в `static/src/` |
| --- | --- | --- | --- |
| Курс и проверка | `course.py` — `get_lesson`, `check_answer` | `GET /api/lesson`, `POST /api/attempts` | `home.js`, `lesson.js` |
| Анкета | `data.py` — `get_profile`, `save_profile` | `GET /api/me`, `PUT /api/me` | `start.js` |
| История | `data.py` — `save_attempt`, `get_progress` | `POST /api/attempts`, `GET /api/me/progress` | `lesson.js`, `home.js` |
| Словарь | `vocabulary.py` — `get_words` | `GET /api/vocabulary` | `vocabulary.js` |
| Speaking | `speaking.py` — `get_prompt` | `GET /api/speaking` | `speaking.js` |
| Игры | `games.py` — `get_round` | `GET /api/games/round` | `games.js` |

Например, попробуй добавить в список `upcoming` внутри `get_words` элемент `{"word": "train", "meaning": "поезд"}`. После перезапуска приложения слово появится в разделе «Впереди». Чтобы проверить ответ Python отдельно от страницы, открой [словарь в JSON](http://127.0.0.1:8000/api/vocabulary).

## Границы примера

- В `parts/` лежат учебные функции. Анкета и попытки сохраняются в памяти одного процесса до перезапуска. Входа по паролю и постоянной базы здесь нет. Используй вымышленные данные. Запускай только локально.
- В Speaking подключена загрузка задания, в играх — данные раунда. Запись звука и игровая механика остаются макетами.
- Папка `static/` доступна браузеру. Держи ключи, файлы доступа и базы вне неё. Модели и внешние сервисы для демонстрации не нужны.

Для проверки API установи `httpx` в то же окружение и выполни в папке `web_demo` команду `python -m unittest -v` тем же интерпретатором.

[Запросы из JavaScript](https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API/Using_Fetch) · [Тело запроса в FastAPI](https://fastapi.tiangolo.com/tutorial/body/) · [Статические файлы](https://fastapi.tiangolo.com/tutorial/static-files/)

Шрифт Onest распространяется по [SIL OFL](static/assets/Onest-LICENSE.txt). Значки в [assets/icons](static/assets/icons) взяты из [Lucide](static/assets/Lucide-LICENSE.txt). Иллюстрации сделаны для шаблона.
