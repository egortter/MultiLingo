# MultiLingo

Запусти сайт на своём ноутбуке, пройди урок, послушай произношение слов и попробуй разговорное задание. Один процесс Python обслуживает и страницы, и API. Для демо не нужны ключи, отдельная база или доступ к серверу команды.

## Первый запуск

Выбери свою систему и раскрой **одну** инструкцию. Запускай команды по порядку. Если видишь ошибку, остановись и проверь [подсказки](#если-что-то-пошло-не-так).

Для новой копии открой терминал в папке, где будет лежать `MultiLingo-demo`. Git скачает сайт и около 190 МБ голосовых моделей. Если папка уже есть, перейди к разделу [Как запускать потом](#как-запускать-потом).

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
git sparse-checkout set web_demo eng_games Audio/Speaking/task_41 Audio/vits-ljs Audio/sherpa-onnx-zipformer-gigaspeech-2023-12-12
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
git sparse-checkout set web_demo eng_games Audio/Speaking/task_41 Audio/vits-ljs Audio/sherpa-onnx-zipformer-gigaspeech-2023-12-12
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
git sparse-checkout set web_demo eng_games Audio/Speaking/task_41 Audio/vits-ljs Audio/sherpa-onnx-zipformer-gigaspeech-2023-12-12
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
3. В [Speaking](http://127.0.0.1:8000/speaking.html) выбери тему интервью и послушай вопрос. Нажми «Записать ответ», разреши микрофон и ответь по-английски. Нажми «Остановить». В «Моих ответах» можно вернуться к каждой записи. Без микрофона можно слушать вопросы и тренироваться вслух.
4. В [играх](http://127.0.0.1:8000/games.html) выбери «Змейку». Нажми «Начать», поворачивай стрелками и собирай буквы по порядку. Пробел ставит игру на паузу.

В локальном демо анкета и прогресс по урокам хранятся до перезапуска. В [«Змейке»](docs/games-snake.md) счёт и ошибки остаются на странице до нового раунда или перезагрузки. [Как связаны страницы, API и ваши функции Python](web_demo/README.md).

## Как запускать потом

Открой терминал в папке `MultiLingo-demo/web_demo`. Если окружение `.venv` уже создано, достаточно одной команды. При первом запуске из скачанной папки начни с создания окружения в инструкции для своей системы.

| Система | Команда |
| --- | --- |
| Windows | `.\.venv\Scripts\python.exe app.py` |
| macOS или Linux | `.venv/bin/python app.py` |

Чтобы обновить демо из `main`, останови сайт и в той же папке выполни `git pull --ff-only origin main`. Повтори две последние команды из инструкции для своей системы. Если ты разрабатываешь модуль в собственной ветке, обновляй демо в отдельной копии.

Для уже скачанного сайта с выборочной загрузкой выполни в корне проекта `git sparse-checkout add eng_games`. Локальный пример без сайта запускается командой `python3 -m eng_games 42` (в Windows — `py -3.12 -m eng_games 42`).

Если ты скачивал демо до появления интервью, после обновления из корня `MultiLingo-demo` выполни `git sparse-checkout add Audio/Speaking/task_41 Audio/sherpa-onnx-zipformer-gigaspeech-2023-12-12`. Проверь загрузку моделей по инструкции ниже.

## Если что-то пошло не так

- **`zsh: command not found: py` или `python.exe`.** На Mac используй блок macOS. Если открыта папка `web_demo`, начни с `python3.12 -m venv .venv`.
- **`git: 'lfs' is not a git command`.** Сначала установи Git LFS и проверь `git lfs version`. Если проект уже скачан, выполни команды восстановления звука ниже.
- **Сайт открылся, но голоса нет.** Если файл `Audio/vits-ljs/vits-ljs.onnx` занимает около 130 байт, Git скачал только указатель. Останови сайт, в папке `MultiLingo-demo` выполни команды ниже и снова запусти сайт из `web_demo`.

  ```sh
  git lfs install --local
  git lfs pull --include="Audio/vits-ljs/vits-ljs.onnx,Audio/sherpa-onnx-zipformer-gigaspeech-2023-12-12/*.onnx"
  ```
- **Хочу попробовать без голосовых моделей.** Можно пропустить установку Git LFS. После `cd MultiLingo-demo` замени обе команды Git одной командой `git sparse-checkout set web_demo eng_games Audio/Speaking/task_41`. Продолжи с `cd web_demo`, при установке замени `requirements-audio.txt` на `requirements.txt`. Урок, анкета и словарь будут доступны без звука.
- **Порт 8000 занят.** Останови ранее запущенный экземпляр через Ctrl+C. Или в последней команде замени `app.py` на `-m uvicorn app:app --host 127.0.0.1 --port 8001` и открой [порт 8001](http://127.0.0.1:8001/).
