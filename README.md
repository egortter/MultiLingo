# MultiLingo

Запусти сайт на своём ноутбуке, пройди урок, послушай произношение слов и попробуй разговорное задание. Один процесс Python обслуживает и страницы, и API. Для демо не нужны ключи, отдельная база или доступ к серверу команды.

## Аудирование ЕГЭ

В [Аудировании](http://127.0.0.1:8000/listening.html) есть задания 1, 2 и 3–9. Выбери вариант, включи запись и отметь ответы. Нажми «Проверить», чтобы увидеть результат. Рядом с английскими фразами есть кнопка озвучки.

Для уже скачанной по этой инструкции копии выполни в корне `MultiLingo-demo` команду `git sparse-checkout add eng_1_9` и перезапусти сайт. В полной копии репозитория материалы уже есть. Для основных записей и проверки достаточно зависимостей из `web_demo/requirements.txt`. Для озвучки строк нужны `Audio/vits-ljs` через Git LFS и `requirements-audio.txt`.

## Первый запуск

Выбери свою систему и раскрой **одну** инструкцию. Запускай команды по порядку. Если видишь ошибку, остановись и проверь [подсказки](#если-что-то-пошло-не-так).

Для новой копии открой терминал в папке, где будет лежать `MultiLingo-demo`. Для аудирования Git скачает ещё около 157 МБ записей. Если папка уже есть, перейди к разделу [Как запускать потом](#как-запускать-потом).

<details>
<summary><strong>macOS · Терминал или iTerm (zsh)</strong></summary>

Проверь инструменты.

```sh
git --version
git lfs version
python3.12 --version
```

Если Git LFS или Python 3.12 отсутствуют и у тебя есть [Homebrew](https://brew.sh/), выполни `brew install git-lfs python@3.12`. Можно установить [Git LFS](https://git-lfs.com/) и [Python 3.12](https://www.python.org/downloads/) отдельно. После установки повтори проверку.

```sh
git clone --branch main --sparse --filter=blob:none https://github.com/egortter/MultiLingo.git MultiLingo-demo
cd MultiLingo-demo
git lfs install --local
git sparse-checkout set web_demo eng_1_9 Audio/vits-ljs Audio/sherpa-onnx-whisper-tiny Audio/sherpa-onnx-zipformer-en-2023-06-26
cd web_demo
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-audio.txt
.venv/bin/python app.py
```

</details>

<details>
<summary><strong>Windows · PowerShell</strong></summary>

Установи [Git для Windows](https://git-scm.com/downloads/win) с Git LFS и [Python 3.12](https://www.python.org/downloads/) для Windows x64 с командой `py`. Открой новое окно PowerShell и проверь версии.

```powershell
git --version
git lfs version
py -3.12 --version
```

Если все три команды показали версии, запусти проект.

```powershell
git clone --branch main --sparse --filter=blob:none https://github.com/egortter/MultiLingo.git MultiLingo-demo
cd MultiLingo-demo
git lfs install --local
git sparse-checkout set web_demo eng_1_9 Audio/vits-ljs Audio/sherpa-onnx-whisper-tiny Audio/sherpa-onnx-zipformer-en-2023-06-26
cd web_demo
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-audio.txt
.\.venv\Scripts\python.exe app.py
```

</details>

<details>
<summary><strong>Linux · Терминал</strong></summary>

Установи Git, [Git LFS](https://git-lfs.com/) и Python 3.12 с поддержкой `venv` через менеджер пакетов своего дистрибутива. Проверь версии.

```sh
git --version
git lfs version
python3.12 --version
```

Если все три команды показали версии, запусти проект.

```sh
git clone --branch main --sparse --filter=blob:none https://github.com/egortter/MultiLingo.git MultiLingo-demo
cd MultiLingo-demo
git lfs install --local
git sparse-checkout set web_demo eng_1_9 Audio/vits-ljs Audio/sherpa-onnx-whisper-tiny Audio/sherpa-onnx-zipformer-en-2023-06-26
cd web_demo
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-audio.txt
.venv/bin/python app.py
```

</details>

Когда увидишь `Uvicorn running`, открой **[MultiLingo на своём ноутбуке](http://127.0.0.1:8000/)**. Оставь терминал открытым. Для остановки нажми Ctrl+C.

## Проверь за минуту

1. В [уроке](http://127.0.0.1:8000/lesson.html) выбери ответ и нажми «Проверить». Под заданием можно посмотреть, какие данные получила функция Python.
2. В [словаре](http://127.0.0.1:8000/vocabulary.html) нажми на динамик у слова *bridge*. В первый раз модели нужно время на загрузку.
3. В [Speaking](http://127.0.0.1:8000/speaking.html) нажми «Попробовать без микрофона». Когда появится расшифровка, нажми «Записать ответ», разреши микрофон, скажи фразу по-английски и нажми «Остановить». Время ответа выбираешь сам.

Анкета и прогресс хранятся до перезапуска. В играх пока показаны макеты. [Как связаны страницы, API и ваши функции Python](web_demo/README.md).

## Как запускать потом

Открой терминал в папке `MultiLingo-demo/web_demo`. Если окружение `.venv` уже создано, достаточно одной команды. При первом запуске из скачанной папки начни с создания окружения в инструкции для своей системы.

| Система | Команда |
| --- | --- |
| Windows | `.\.venv\Scripts\python.exe app.py` |
| macOS или Linux | `.venv/bin/python app.py` |

Чтобы обновить демо из `main`, останови сайт и в той же папке выполни `git pull --ff-only origin main`. Повтори две последние команды из инструкции для своей системы. Если ты разрабатываешь модуль в собственной ветке, обновляй демо в отдельной копии.

## Если что-то пошло не так

- **`zsh: command not found: py` или `python.exe`.** На Mac используй блок macOS. Если открыта папка `web_demo`, начни с `python3.12 -m venv .venv`.
- **`git: 'lfs' is not a git command`.** Сначала установи Git LFS и проверь `git lfs version`. Если проект уже скачан, выполни команды восстановления звука ниже.
- **Сайт открылся, но голоса нет.** Если файл `Audio/vits-ljs/vits-ljs.onnx` занимает около 130 байт, Git скачал только указатель. Останови сайт, в папке `MultiLingo-demo` выполни команды ниже и снова запусти сайт из `web_demo`.

  ```sh
  git lfs install --local
  git lfs pull --include="Audio/vits-ljs/vits-ljs.onnx,Audio/sherpa-onnx-whisper-tiny/*.onnx,Audio/sherpa-onnx-zipformer-en-2023-06-26/*.onnx"
  ```
- **Хочу попробовать без голосовых моделей.** Можно пропустить установку Git LFS. После `cd MultiLingo-demo` замени обе команды Git одной командой `git sparse-checkout set web_demo eng_1_9`. Продолжи с `cd web_demo`, при установке замени `requirements-audio.txt` на `requirements.txt`. Урок, анкета, словарь и аудирование будут доступны без синтеза речи. Исходные MP3 можно слушать.
- **Порт 8000 занят.** Останови ранее запущенный экземпляр через Ctrl+C. Или в последней команде замени `app.py` на `-m uvicorn app:app --host 127.0.0.1 --port 8001` и открой [порт 8001](http://127.0.0.1:8001/).
