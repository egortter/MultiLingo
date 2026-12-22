# SELECT по данным MultiLingo с сервера

Попросите у преподавателя свой код. Его нельзя пересылать одноклассникам, добавлять в Git, в команды или в адрес сайта. При потере кода попросите преподавателя перевыпустить его.

### Windows · PowerShell

Откройте терминал в папке для проекта. Если у вас уже есть собственный файл `ml_sql.py`, скачайте консоль в другую папку.

```powershell
curl.exe -fsS https://english.elcyan.online/ml_sql.py -o ml_sql.py
py ml_sql.py
```

### Mac или Linux

```sh
curl -fsS https://english.elcyan.online/ml_sql.py -o ml_sql.py
python3 ml_sql.py
```

Нужен Python 3.9 или новее с модулем SQLite. Устанавливать библиотеки через pip не требуется. На следующих занятиях достаточно второй строки. Если скачивание завершилось ошибкой, остановитесь и проверьте соединение.

### В консоли

Вставьте свой код из 32 символов и нажмите Enter. Ввод не отображается. После подключения появится количество строк. Каждую команду вводите одной строкой. Для выхода используйте `.quit`.

```text
.tables
.schema users
.schema attempts
```

```sql
SELECT COUNT(*) FROM users;
SELECT id, learning_goal FROM users ORDER BY id;
SELECT user_id, COUNT(*) AS attempts FROM attempts GROUP BY user_id;
SELECT u.id, COUNT(a.id) AS attempts FROM users u LEFT JOIN attempts a ON a.user_id = u.id GROUP BY u.id ORDER BY u.id;
```

Последний запрос покажет в том числе учеников без попыток. Для каждого запроса программа получает с VPS свежие разрешённые поля, создаёт таблицы в оперативной памяти ноутбука и выполняет SELECT. Текст SQL остаётся на ноутбуке. Запись в рабочую базу недоступна. При ошибке связи программа не подставляет старые или вымышленные строки. Вывод ограничен первыми 20 строками, для просмотра остальных используйте `ORDER BY`, `LIMIT` и `OFFSET`.

| Таблица | Какие поля доступны |
| --- | --- |
| users | id, learning_goal |
| web_profiles | user_id, occupation |
| interests | id, user_id, category |
| attempts | id, user_id, activity_type, score, max_score |
| observations | id, user_id, attempt_id, item_key, is_correct |
| goals | id, user_id, item_key, attempts_count, correct_count, wrong_count, status |

Показываются только категории анкеты и результаты упражнений уроков поддерживаемого формата. Таблица `sessions` всегда пустая, даже когда кто-то вошёл на сайт. Поля входа, имена и свободный текст недоступны. Цифровые идентификаторы позволяют связывать записи между таблицами. Не публикуйте результаты с данными других людей.

Гостевая версия сайта и временная проверка регистрации не пишут в постоянную базу. Если количество пользователей равно нулю, запрос отработал и в этой базе пока нет зарегистрированных учеников.
