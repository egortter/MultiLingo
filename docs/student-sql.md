# Как выполнять SELECT в MultiLingo

Нужны Python 3 с модулем SQLite и один файл `ops/inspect_db.py`. Переключать ветку, настраивать сервер или входить на сайт не нужно.

## 1. Запуск на своём компьютере

Если файл уже есть в вашей ветке, выполните `py ops/inspect_db.py --sample` на Windows или `python3 ops/inspect_db.py --sample` на Mac. Если файла нет, откройте терминал в отдельной папке и выполните команды для своей системы. Для повторного запуска достаточно второй строки.

**Windows · PowerShell**

```powershell
curl.exe -fL https://raw.githubusercontent.com/egortter/MultiLingo/codex/2026-12-22-multilingo-accounts/ops/inspect_db.py -o multilingo_sql.py
py multilingo_sql.py --sample
```

**macOS · Терминал или Linux**

```sh
curl -fL https://raw.githubusercontent.com/egortter/MultiLingo/codex/2026-12-22-multilingo-accounts/ops/inspect_db.py -o multilingo_sql.py
python3 multilingo_sql.py --sample
```

Учебная база создаётся в памяти на вашем ноутбуке. В ней шесть таблиц по схеме проекта и вымышленные данные. При выходе изменения исчезают. В этом режиме нет подключения к VPS, команда `.live` отключена.

## 2. Примеры

Вводите по одной строке. Команда `.tables` покажет список таблиц, `.schema users` — структуру одной таблицы, `.quit` закроет консоль.

```sql
SELECT id, display_name, learning_goal FROM users;
SELECT user_id, activity_type, score FROM attempts ORDER BY id;
SELECT u.display_name, COUNT(a.id) FROM users u LEFT JOIN attempts a ON a.user_id = u.id GROUP BY u.id ORDER BY u.id;
```

У Alex две попытки, у Sam одна, у Kim ноль. `LEFT JOIN` сохраняет ученика без попыток, а `COUNT(a.id)` считает только найденные попытки.

## 3. Открыть свой настоящий файл

Вместо `--sample` укажите путь к существующему файлу. Например, если вы сохранили скрипт рядом с `dictionary.db` в корне `main`, выполните `py multilingo_sql.py dictionary.db` на Windows или `python3 multilingo_sql.py dictionary.db` на Mac. Введите `SELECT word, meaning FROM cards LIMIT 10;`.

Для локального приложения Тимофея путь по умолчанию — `data/english_app.db` относительно папки запуска. Если задана переменная `ENGLISH_APP_DB_PATH`, используйте её значение. Анкета хранится в `users` и `interests`. `SELECT id, login_hash, password_hash FROM users` показывает сохранённые значения обоих хешей в локальной консоли. Не выкладывайте их в чат и в Git. Файл откроется только для чтения. Если его нет, консоль сообщит об ошибке. В гостевой версии сайта прогресс хранится в памяти процесса.

Данные на ноутбуках и рабочая база на сервере разделены. Не передавайте другим людям файлы с реальными анкетами, паролями или сеансами.
