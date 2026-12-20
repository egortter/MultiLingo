# MultiLingo

Запусти сайт на своём ноутбуке, пройди урок, послушай произношение слов и попробуй разговорное задание. Один процесс Python обслуживает и страницы, и API. Для демо не нужны ключи, отдельная база или доступ к серверу команды.

## 1. Скачай проект

Понадобятся [Git](https://git-scm.com/downloads), [Git LFS](https://git-lfs.com/) и [Python 3.12](https://www.python.org/downloads/) для твоей системы. Для Windows выбирай 64-битный Python с командой `py`. После установки открой новое окно PowerShell на Windows или Терминала на macOS.

В терминале перейди в папку, где будешь хранить проект. Если уже работаешь в MultiLingo, открой терминал на папку выше. Команды создадут отдельную копию `MultiLingo-demo`. Для озвучки и распознавания скачается около 287 МБ моделей.

```sh
git clone --branch codex/2026-12-20-multilingo-start --single-branch --sparse --filter=blob:none https://github.com/egortter/MultiLingo.git MultiLingo-demo
cd MultiLingo-demo
git lfs install --local
git sparse-checkout set web_demo Audio/vits-ljs Audio/sherpa-onnx-whisper-tiny Audio/sherpa-onnx-zipformer-en-2023-06-26
cd web_demo
```

Дождись завершения каждой команды. Теперь в текущей папке должны быть `app.py` и `requirements-audio.txt`.

## 2. Запусти сайт

Выбери один блок для своей системы. Первые две команды создают окружение внутри `web_demo` и ставят зависимости. Последняя запускает сайт.

**Windows · PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-audio.txt
.\.venv\Scripts\python.exe app.py
```

**macOS или Linux · Терминал**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-audio.txt
.venv/bin/python app.py
```

Когда увидишь `Uvicorn running`, открой **[MultiLingo на своём ноутбуке](http://127.0.0.1:8000/)**. Оставь терминал открытым. Для остановки нажми Ctrl+C.

## 3. Проверь за минуту

1. В [уроке](http://127.0.0.1:8000/lesson.html) выбери ответ и нажми «Проверить». Под заданием можно посмотреть, какие данные получила функция Python.
2. В [словаре](http://127.0.0.1:8000/vocabulary.html) нажми на динамик у слова *bridge*. В первый раз модели нужно время на загрузку.
3. В [Speaking](http://127.0.0.1:8000/speaking.html) нажми «Попробовать без микрофона». Когда появится расшифровка, нажми «Записать ответ», разреши микрофон, скажи фразу по-английски и нажми «Остановить». Время ответа выбираешь сам.

Анкета и прогресс хранятся до перезапуска. В играх пока показаны макеты. [Как связаны страницы, API и ваши функции Python](web_demo/README.md).

## Как запускать потом

Открой терминал в папке `MultiLingo-demo/web_demo`. Достаточно одной команды.

| Система | Команда |
| --- | --- |
| Windows | `.\.venv\Scripts\python.exe app.py` |
| macOS или Linux | `.venv/bin/python app.py` |

Чтобы получить обновления этой ветки, останови сайт, в той же папке выполни `git pull --ff-only` и повтори установку зависимостей и запуск из шага 2.

## Если что-то пошло не так

- **В своей копии не вижу `web_demo`.** Скачай ветку из шага 1 в отдельную папку. В ней уже собраны урок, словарь и Speaking.
- **Сайт открылся, но голоса нет.** Если файл `Audio/vits-ljs/vits-ljs.onnx` занимает около 130 байт, Git скачал только указатель. Останови сайт, в папке `MultiLingo-demo` выполни команды ниже и снова запусти сайт из `web_demo`.

  ```sh
  git lfs install --local
  git lfs pull --include="Audio/vits-ljs/vits-ljs.onnx,Audio/sherpa-onnx-whisper-tiny/*.onnx,Audio/sherpa-onnx-zipformer-en-2023-06-26/*.onnx"
  ```
- **Хочу попробовать без голосовых моделей.** В шаге 1 после `cd MultiLingo-demo` выполни только `git sparse-checkout set web_demo` и `cd web_demo`. В шаге 2 замени `requirements-audio.txt` на `requirements.txt`. Урок, анкета и словарь будут доступны без звука.
- **Порт 8000 занят.** Останови ранее запущенный экземпляр через Ctrl+C. Или в последней команде замени `app.py` на `-m uvicorn app:app --host 127.0.0.1 --port 8001` и открой [порт 8001](http://127.0.0.1:8001/).
