# Проверка источников Textbook Practice

Один вопрос на сайте соответствует одному пункту печатного упражнения. Заголовки для поиска, уровни A1–C2, подсказки, примеры и пояснения подготовлены для MultiLingo. Инструкции могут быть сокращены или уточнены. Пропуски записаны как `___`. В упражнениях на разбор из An Advanced English Grammar взяты пронумерованные предложения, конкретные вопросы для разбора и варианты подготовлены для сайта. Состав вариантов отмечен отдельно под каждым заданием.

| Пособие и файл | Автор | Пунктов | Исходный набор вариантов | Условия |
|---|---|---:|---:|---|
| [Spotlight 9 · Student’s Book](https://edu.tatar.ru/upload/storage/org6297/files/Spotlight_9_SB_compressed.pdf) | Virginia Evans, Jenny Dooley, Olga Podolyako, Julia Vaulina | 14 | 6 | Предоставленный экземпляр. Открытая лицензия не подтверждена. |
| [BC Reads: Adult Literacy Fundamental English – Course Pack 4](https://openlibrary-repo.ecampusontario.ca/jspui/bitstream/123456789/374/2/BC-Reads-Adult-Literacy-Fundamental-English-Course-Pack-4-1453247645.pdf) | Shantel Ivits | 100 | 28 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [ESL Worksheets](https://s3.amazonaws.com/files.commons.gc.cuny.edu/wp-content/blogs.dir/39475/files/2025/06/Full-2.pdf) | Nooshi Borhan | 154 | 33 | [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) |
| [Advanced Academic Grammar for ESL Students](https://s3.amazonaws.com/files.commons.gc.cuny.edu/wp-content/blogs.dir/39475/files/2025/05/ESL115G-OER-Textbook.pdf) | Rebecca Al Haider | 65 | 22 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [An Advanced English Grammar, with Exercises](https://upload.wikimedia.org/wikipedia/commons/b/bf/An_advanced_English_grammar%2C_with_exercises_%28IA_advancedenglishg00kitt%29.pdf) | George Lyman Kittredge and Frank Edgar Farley | 48 | 0 | [Public domain (1913)](https://commons.wikimedia.org/wiki/File:An_advanced_English_grammar,_with_exercises_(IA_advancedenglishg00kitt).pdf#Licensing) |

BC Reads 4 — Download this book for free at http://open.bccampus.ca

ESL Worksheets имеет ограничение на коммерческое использование. PDF-файлы не входят в репозиторий. Ссылки ведут на конкретное издание. Для просмотра в других изданиях нумерация может отличаться.

## Проверка и добавление заданий

1. Найти в книге номер пункта и сверить сам текст, инструкцию и ключ. Внести источник в `web_demo/parts/textbook_editions.json`, пункт в `web_demo/parts/textbook_tasks.json`. Сохранять стабильный уникальный id. При замене исходного упражнения использовать новый id. Поле `book_page` означает печатный номер, `pdf_page` считается с единицы от обложки, `item` содержит расположение на странице. В `original_choices` указывать true только для полного исходного набора.
2. Скачать указанные издания в отдельный каталог по схеме `<каталог>/<ключ издания>/book.pdf`. Выполнить `python ops/verify_textbook_exercises.py <каталог>` с установленным pypdfium2. Скрипт проверяет контрольные суммы, число листов и вхождение текста задания на указанном листе без учёта регистра, пробелов и пунктуации. Для отдельных слов дополнительно проверить номер вручную. Правильность вариантов и ключей скрипт не определяет.
3. В Spotlight 9 нет текстового слоя. Вручную сверены лист 94 (с. 95, упр. 8, пункты 1–8), лист 145 (с. 147, упр. 7, пункт 1) и лист 146 (с. 148, упр. 2, пункты 1–3, 5–6).
4. Из `web_demo` запустить `python -B -m unittest -q test_textbooks test_textbook_sources`. Из корня запустить `node --test tests/textbooks-ui.test.cjs` с jsdom. Можно передать путь к действующему набору статических файлов в `MULTILINGO_STATIC` для двух проверок карточек главной страницы.

## Сохранение прогресса

В новой таблице `book_practice` отдельно учитываются ответы и открытый вопрос по каждому уровню. Старая `textbook_practice` сохраняется без изменений. Датированные попытки обоих наборов остаются в `textbook_attempts` и входят в статистику времени и точности. Число пройденных вопросов по уровням относится к действующему набору. Прежняя ссылка с известным устаревшим идентификатором открывает текущий набор с пояснением.

Действующий сайт уже подключает маршруты практики и статистики. В основной ветке добавлена точка входа для совместимой версии сервера и гостевого режима. На сервере сохраняются существующие общие модули, оформление главной страницы и обработчики других разделов.
