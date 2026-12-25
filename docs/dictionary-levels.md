# Уровень слов в словаре сайта

24 декабря 2026 года я обновил пороги в службе словаря по ревизии
[`71a19a8`](https://github.com/egortter/MultiLingo/blob/71a19a8d00eff903d14b39cfdb1035e510789afd/vocabulary/main.py#L135-L149).
У `banana` осталось 52 балла. Теперь и сайт, и `main` показывают B1.

| Версия | Баллы для C1 | Баллы для B1 | Уровень banana |
| --- | --- | --- | --- |
| [До обновления](https://github.com/egortter/MultiLingo/blob/2da8b493a6265e598612260ee0926ba7758f0c71/vocabulary/main.py#L101-L115) | 42–53 | 62–69 | C1 |
| После обновления | 20–34 | 45–57 | B1 |

`wordfreq 3.1.1` даёт для `banana` частотность 4,0. Функция `get_freq_score`
в `vocabulary/ai.py` переводит её в баллы. Уровень определяется без запроса
к языковой модели. [Служба вычисляет его при каждой выдаче](https://github.com/egortter/MultiLingo/blob/2da8b493a6265e598612260ee0926ba7758f0c71/web_demo/dictionary_service.py#L149-L151).
Для уже сохранённых слов достаточно обновить страницу.

## Как воспроизвести обновление

Веб-приложение и служба словаря обновляются отдельно. В `main` уже есть
новые пороги. [Файл обновления](../ops/dictionary-levels-2da8b49.patch)
предназначен только для копии словаря из [PR №52](https://github.com/egortter/MultiLingo/pull/52)
на `2da8b49`. Он сохраняет фильтрацию скрытых карточек и добавляет
проверку `banana` со старым значением частотности в базе.

В отдельной копии этой версии под Linux с зависимостями словаря укажите
в `PATCH` абсолютный путь к файлу обновления. Выполните из корня копии

```sh
git apply --check "$PATCH"
git apply "$PATCH"
(cd vocabulary && python3 -B -c 'from main import get_frequency, get_level_api; print(get_frequency("banana"), get_level_api("banana"))')
python3 -I -B web_demo/check_flashcards.py
python3 -I -B web_demo/check_words_storage.py
```

Ожидаемый результат для слова — `52 B1`. При сборке сайта нужно использовать
ту же версию `web_demo/check_flashcards.py`, что и в службе словаря.

## Проверка после установки

Я сравнил все 101 значение от 0 до 100 с `get_level_api` из `71a19a8`.
Через работающую службу на тестовых данных получил B1 для карточки,
рекомендации, повторения и описания слова. На временной базе проверил
`GET /api/vocabulary` после регистрации и повторного входа. Уровень остался B1.
