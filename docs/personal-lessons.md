# Персональные уроки

После входа откройте `index.html#personal`. Кнопка **Create my lesson** запускает генератор Миланы.
Можно уйти со страницы и вернуться позже. **Try a sample · A2** открывает проверенный
пример Video games из девяти заданий без обращения к модели. Пример не меняет уровень.
Ответы в обоих режимах учитываются в статистике и повторении. Пропущенные задания можно
найти в **Words & activities**. **Continue lesson** ведёт к первому нерешённому заданию.

## Данные и проверка

Сервер берёт владельца из сеанса. Временная копия профиля для генератора содержит
уровень, код цели, выбранные интересы и материал для повторения из `goals`.
Служебные ключи общего курса вида `lesson:101` пропускаются. Словарь карточек ведётся
отдельно. Когда подошло меньше трёх слов, генератор запрашивает семь новых.

* `POST /api/my-lessons` ставит урок в очередь. Повторный запрос во время сборки не создаёт дубликат.
* `GET /api/my-lessons` возвращает состояние, историю, слова и прогресс.
* `POST /api/my-lessons/sample` один раз сохраняет пример для ученика.
* `GET /api/my-lessons/{id}` выдаёт задания без ключей ответов.
* `POST /api/my-lessons/{id}/attempts` принимает `exercise_id`, `answer` и необязательное `duration_seconds`.

В общей SQLite таблица `personal_lessons` хранит уроки, `lesson_attempts` связывает
задания с `attempts`. Метод Тимофея `create_attempt` обновляет наблюдения, цели и статистику.
Пример для проверки в консоли базы (подставьте свой номер ученика).

```sql
SELECT id,source,status,level,topic FROM personal_lessons WHERE user_id=2 ORDER BY id DESC;
SELECT lesson_id,exercise_id,score FROM lesson_attempts t JOIN attempts a ON a.id=t.attempt_id AND a.user_id=t.user_id WHERE t.user_id=2;
SELECT item_type,item_key,status,next_review_at FROM goals WHERE user_id=2;
```

В проверке текста используются эталон, нормализация и некоторые сокращения.
При свободном письме проверяется лишь объём в 20–40 английских слов и показывается образец.
Автоматической проверки смысла и достоверности ответов модели нет.
Задания с некорректной структурой пропускаются. При остатке меньше четырёх заданий
или двух видов активности сборка завершается с предложением повторить попытку.

## Обновление

Для сервера с одним процессом сайта предусмотрена одна очередь. При перезапуске
незавершённая сборка повторится. В автономном режиме доступен пример.
После изменений в `lessons/` обновите сборку в ветке сайта и проверьте её до выпуска.

```sh
git fetch origin main
python ops/export_lessons.py --ref origin/main
python ops/export_lessons.py --ref origin/main --check
(cd web_demo && python -B -m unittest discover)
python -B tests/check_accounts.py /path/to/backend
node --test tests/personal.test.cjs
```

Сборка использует функции из `lessons` и открытый сертификат учебного API из
`cloud_ru/endpoint.py`. При изменении зависимостей или формата заданий проверьте
`ops/export_lessons.py` и `web_demo/parts/lesson_tasks.py`.
