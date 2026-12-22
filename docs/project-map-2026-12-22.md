# Как собран MultiLingo · 22 декабря 2026 года

Сверил ветки GitHub, исходники на VPS и восемь файлов JavaScript, которые отдаёт сайт. Серверную часть делали вместе. Ученические модули отвечают за данные и учебные задачи. Со стороны организаторов сделаны страницы, API сайта, подключение модулей, доступ к GigaChat и эксплуатация сервера.

## Что доходит до сайта

| Раздел | Что сделали ребята | Что подключено к интерфейсу |
| --- | --- | --- |
| Аккаунты, анкета и прогресс | Тимофей написал [схему SQLite](https://github.com/egortter/MultiLingo/blob/8acfa365ddac6ab8d13563569b5f29902781b84f/app/db.py#L34-L107) и [FastAPI с 16 маршрутами](https://github.com/egortter/MultiLingo/blob/8acfa365ddac6ab8d13563569b5f29902781b84f/app/main.py#L164-L485). | [Формы и проверка сеанса](https://github.com/egortter/MultiLingo/blob/71d44c761c004732f8e917b6ce931bf564ce5264/web_demo/accounts.py#L93-L162) вызывают его функции. [Анкета и прогресс](https://github.com/egortter/MultiLingo/blob/71d44c761c004732f8e917b6ce931bf564ce5264/web_demo/account_data.py) используют шесть постоянных таблиц. Организаторы разместили базу на сервере и настроили копирование. |
| Словарь | Аяз написал [работу с карточками, перевод и повторение](https://github.com/egortter/MultiLingo/tree/dbe5ad44eac99e0fb4f2802a238647f636f94365/vocabulary). | [Служба словаря](https://github.com/egortter/MultiLingo/blob/9318265c8a581f357895640bf435fad67f798d31/web_demo/dictionary_service.py#L18-L59) вызывает перевод, чтение и добавление слов. Файлы карточек временные и зависят от запуска сайта. После перезапуска список может стать пустым. |
| Speaking и аудирование | Андрей подготовил [озвучку, распознавание и материалы](https://github.com/egortter/MultiLingo/tree/b78d489e61cf81f54ccb0188c087f13f075b4330/Audio). | Сайт [вызывает TTS и STT](https://github.com/egortter/MultiLingo/blob/b78d489e61cf81f54ccb0188c087f13f075b4330/web_demo/parts/voice.py#L31-L108). [Проверку ответов аудирования](https://github.com/egortter/MultiLingo/blob/0e2a54055a76d1afad96b17ffe10f76326a2ea6c/web_demo/parts/listening.py#L77-L91) написали организаторы. Модуль оценки устного ответа `Audio/check_answer.py` в сценарии интервью не вызывается. |
| Уроки | У Миланы есть [четыре модуля упражнений](https://github.com/egortter/MultiLingo/tree/cff8f711ffa249c5af7e58696f9f063bd675a11f/lessons) с обращениями к модели и вводом в терминале. | Сайт пока показывает [фиксированное задание A day in London](https://github.com/egortter/MultiLingo/blob/b78d489e61cf81f54ccb0188c087f13f075b4330/web_demo/parts/course.py). Выбранный вариант проверяется на сервере и результат сохраняется. |
| Игры | Егор добавил [выбор пяти слов по словарю](https://github.com/egortter/MultiLingo/blob/7430f26c5d79e9cdda817db7758cce4cf1de5748/vocabulary_loader.py#L29-L71) и [вызов из консоли](https://github.com/egortter/MultiLingo/blob/7430f26c5d79e9cdda817db7758cce4cf1de5748/dp.py). | Страница показывает [макеты](https://github.com/egortter/MultiLingo/blob/b78d489e61cf81f54ccb0188c087f13f075b4330/web_demo/static/games.html#L15-L41). Маршрут игры отдаёт [постоянный набор слов](https://github.com/egortter/MultiLingo/blob/b78d489e61cf81f54ccb0188c087f13f075b4330/web_demo/parts/games.py). |

## Почему у сайта и у Тимофея есть API

У сайта свои маршруты `/api/*`. У приложения Тимофея свои `/api/v1/*`. В текущей сборке сайт импортирует нужные обработчики Тимофея как функции Python. Все 16 маршрутов отдельного приложения публиковать для этого не требуется.

### Как сохраняется ответ на уроке

1. [Страница урока](https://github.com/egortter/MultiLingo/blob/b78d489e61cf81f54ccb0188c087f13f075b4330/web_demo/static/src/lesson.js#L44-L60) отправляет номер упражнения и ответ в `POST /api/attempts`.
2. [API сайта](https://github.com/egortter/MultiLingo/blob/71d44c761c004732f8e917b6ce931bf564ce5264/web_demo/app.py#L42-L65) определяет ученика по сеансу и проверяет ответ через `course.check_answer`.
3. [Связующий код](https://github.com/egortter/MultiLingo/blob/71d44c761c004732f8e917b6ce931bf564ce5264/web_demo/account_data.py#L57-L77) вызывает [функцию Тимофея create_attempt](https://github.com/egortter/MultiLingo/blob/8acfa365ddac6ab8d13563569b5f29902781b84f/app/main.py#L322-L397). Она записывает попытку, результаты по теме и обновляет цель. Сайт считает прогресс и возвращает его странице.

[Клиент GigaChat](https://github.com/egortter/MultiLingo/blob/b78d489e61cf81f54ccb0188c087f13f075b4330/cloud_ru/client.py#L55-L66) и [сервер доступа к модели](https://github.com/egortter/MultiLingo/blob/b78d489e61cf81f54ccb0188c087f13f075b4330/cloud_ru/gateway.py) сделаны со стороны организаторов. Ребята определяют, что запрашивать у модели и как обрабатывать ответ. Например, [перевод в словаре](https://github.com/egortter/MultiLingo/blob/dbe5ad44eac99e0fb4f2802a238647f636f94365/vocabulary/ai.py#L11-L17) использует `ask()`.

## Какие версии сравнивал

- [main на b78d489](https://github.com/egortter/MultiLingo/tree/b78d489e61cf81f54ccb0188c087f13f075b4330/web_demo) содержит гостевой вариант с хранением прогресса в памяти. На момент проверки [сайт](https://english.elcyan.online/healthz) сообщил `71d44c7` и `accounts=true`. Версия включает [подключение аккаунтов](https://github.com/egortter/MultiLingo/pull/25) и отдельно установленные разделы словаря и аудирования.
- Ветка `backend` отстаёт. Четыре файла аккаунтов на VPS совпали с `app/` из `dictionary_feature` на `8acfa36`. Пять файлов модуля словаря совпали с более ранним `dbe5ad4`. Проверять весь сайт только по последнему коммиту одной из веток недостаточно.
- По HTTPS сверил версии `auth.js`, `start.js`, `lesson.js`, `games.js`, `speaking.js`, `listening.js`, `selection.js` и `vocabulary.js`. Отдельно проверил ответы 401 без входа на запросы сеанса, урока, словаря, интервью и игрового раунда. Новые аккаунты не создавал, запись микрофона и полный проход урока в этой проверке не запускал.
