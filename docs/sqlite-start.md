# Как запустить SQLite для MultiLingo

Предлагаю начать с одной цели на ученика. У первого цель «путешествия», у второго «учёба». Оба значения должны сохраниться после перезапуска и повторного входа. За номер ученика отвечает `current_user` на сервере.

## Где появятся таблицы

| Где запущен Python | Какой файл он открывает |
| --- | --- |
| На ноутбуке, если переменная не задана | В примере ниже — `~/.multilingo/dev.sqlite3` конкретного разработчика |
| В проверках выпуска и гостевом режиме на сервере | Временный файл. Служба задаёт его путь через `MULTILINGO_DB_PATH` |
| В проверенном выпуске с включённым входом | Постоянный файл, путь к которому служба передаёт через ту же переменную |

В Git отправляем код создания таблиц. У каждого разработчика свои тестовые данные. После выпуска сервер запускает тот же код со своим путём к файлу. Ученики обращаются к сайту через FastAPI. Подключаться к серверу по SSH для работы с анкетой не потребуется.

## Минимальный пример для Тимофея

В [проекте схемы](../cursedfile666.md) у `profile` предусмотрена одна запись. Для общего сайта нужна одна запись **на каждого ученика**. Внешний ключ связывает анкету с аккаунтом, а первичный ключ запрещает две анкеты для одного ученика.

Пример для будущего `web_demo/parts/db.py`. Проверь его сначала на новой тестовой базе. Сейчас загрузчик берёт файлы Python из `web_demo/parts/` и пропускает отдельные файлы `.sql`. В этом примере SQL лежит внутри Python.

```python
import os
import sqlite3
from contextlib import closing
from pathlib import Path


def connect():
    local = Path.home() / ".multilingo" / "dev.sqlite3"
    path = Path(os.environ.get("MULTILINGO_DB_PATH", local))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = ON")
    return db


def init_db():
    with closing(connect()) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS learners (
                id INTEGER PRIMARY KEY,
                login TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS profile (
                learner_id INTEGER PRIMARY KEY REFERENCES learners(id),
                learning_goal TEXT NOT NULL
            )
        """)
        db.commit()
```

[sqlite3.connect](https://docs.python.org/3/library/sqlite3.html) создаст файл при первом подключении, если папка доступна для записи. [Контроль внешних ключей](https://www.sqlite.org/foreignkeys.html) нужно включать для каждого соединения. По завершении работы закрой соединение. При изменении данных явно подтверди запись через `commit()`.

В [app.py](../web_demo/app.py) подключи `init_db()` при [старте FastAPI](https://fastapi.tiangolo.com/advanced/lifespan/). Дополни существующие импорты и замени одну строку создания приложения. Второй экземпляр `FastAPI` не нужен.

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI
from parts.db import init_db


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


app = FastAPI(title="MultiLingo · учебный пример", lifespan=lifespan)
```

## Что делать дальше

1. **Аяз** реализует вход и определяет `user_id` по действующему сеансу. Для создания аккаунта передаёт Тимофею логин и хеш пароля. Пароль, его хеш и cookie не включаем в ответы анкеты.
2. **Тимофей** подключает чтение и запись в [parts/data.py](../web_demo/parts/data.py). Начни с поля `goal` из `PUT /api/me`. Сохрани его в `profile.learning_goal` для `learner_id = user_id`. При `GET /api/me` верни `{"goal":"travel"}` или `{}`, если анкеты ещё нет. Перед выпуском согласуй оставшиеся поля анкеты. В запросах используй параметры `?`.
3. **Вместе** проверьте два вымышленных аккаунта и повторный вход после перезапуска с тем же файлом. Гостевой номер нельзя использовать как номер зарегистрированного ученика. Далее привяжите к владельцу интересы, попытки и цели. Владелец наблюдения определяется по попытке.
4. **До общего запуска** проверьте совместимость с гостевым режимом в отдельной ветке. Он пока использует `data.profiles`, `data.attempts` и `data.lock`. Для настоящего входа нужна совместная проверка API, изоляции учеников и восстановления резервной копии. Настройку постоянного каталога и включение режима аккаунтов берёт на себя администратор сайта.

## Когда одной команды уже мало

Правильная запись — [`CREATE TABLE IF NOT EXISTS`](https://www.sqlite.org/lang_createtable.html). Повторный запуск оставит существующую таблицу как есть. Если в коде появится поле `english_level`, старая таблица его автоматически не получит. Подготовьте отдельное [изменение схемы](https://www.sqlite.org/lang_altertable.html), например `ALTER TABLE profile ADD COLUMN english_level TEXT`, и примените его один раз с учётом версии базы. Сначала проверьте на копии, что старые цели сохранились.
