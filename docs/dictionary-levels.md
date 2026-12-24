# Почему у banana были разные уровни в словаре и в main

24 декабря 2026 года в 10:15 МСК я проверил установленный словарь и `main`.
В обоих случаях у `banana` 52 балла. Различаются пороги в `get_level_api`.

| Версия | Баллы для C1 | Баллы для B1 | Уровень banana |
| --- | --- | --- | --- |
| [Словарь на сайте](https://github.com/egortter/MultiLingo/blob/2da8b493a6265e598612260ee0926ba7758f0c71/vocabulary/main.py#L101-L115) | 42–53 | 62–69 | C1 |
| [Изменение Аяза](https://github.com/egortter/MultiLingo/blob/71a19a8d00eff903d14b39cfdb1035e510789afd/vocabulary/main.py#L135-L149) | 20–34 | 45–57 | B1 |

Уровень слова — оценка по частотности. В `vocabulary/ai.py` функция
`get_freq_score` переводит частотность из `wordfreq` в баллы. Для этой
оценки словарь не обращается к языковой модели.

## Как повторить проверку

В окружении проекта с `wordfreq==3.1.1` из корня каждой версии выполните

```sh
(cd vocabulary && python3 -B -c 'from main import get_frequency, get_level_api; print(get_frequency("banana"), get_level_api("banana"))')
```

Я сверил установленные файлы `vocabulary/main.py`, `vocabulary/ai.py` и
`web_demo/dictionary_service.py` с версией `2da8b49` из [PR №52](https://github.com/egortter/MultiLingo/pull/52).
На тестовых данных в памяти служба вернула C1 и для сохранённой карточки,
и для рекомендации. При том же значении `zipf_frequency("banana", "en") = 4.0`
функция из `71a19a8` вернула B1.

## Что проверить при обновлении

Автообновление веб-приложения уже увидело `71a19a8`. Служба словаря
обновляется отдельно. При переносе новых порогов нужно сохранить изменения
службы для работы с карточками сайта и повторить проверку в обоих списках.
[Служба вычисляет уровень при каждой выдаче](https://github.com/egortter/MultiLingo/blob/2da8b493a6265e598612260ee0926ba7758f0c71/web_demo/dictionary_service.py#L149-L151),
поэтому заново добавлять слова не потребуется.
