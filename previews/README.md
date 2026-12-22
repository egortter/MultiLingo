# MultiLingo Studio

Сравниваем два оформления на одинаковых учебных данных. Эту папку не нужно переносить на сервер.

Запусти из корня репозитория в отдельном окружении Python 3.12.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r web_demo/requirements.txt
.venv/bin/python -I -B previews/preview.py
```

- [Studio](http://localhost:18761/stats.html?design=studio) и [обычное оформление](http://localhost:18761/stats.html?design=classic) меняются кнопкой внизу справа. Выбор сохраняется при переходах.
- В [карточках](http://localhost:18761/cards.html?design=studio) попробуй переворот, оценку от 1 до 4 и листание в All words. В [Word Blast](http://localhost:18761/wordblast.html?design=studio) заполни пропуски с клавиатуры. В [уроке](http://localhost:18761/lesson.html?id=101&design=studio) выдели слово и нажми Save word.
- Для графика ответь на задание и вернись в Progress. Сравни попытки, время и точность за 7 и 30 дней. Запросы проходят через тот же API статистики, что и на сайте. Даты считаются в UTC.
- Уроки, статистика и сеансы используют временную SQLite. История и словарь вымышлены. Подбор примеров, перевод и интервалы повторений имитируются локально. Голосовые модели отключены. Используй только учебные данные. Остановка через Ctrl+C удаляет временную базу.

Идеи для поведения интерфейса и ссылки на Open UI собраны в [шаблонах](../docs/open-ui-multilingo.md). Проверки с Node 24 и jsdom запускаются командой `node --test previews/studio/studio.test.cjs`.
