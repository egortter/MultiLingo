"""По одному готовому заданию на каждую функцию Миланы из ветки lessons."""

EXERCISES = {
    # words.choose_the_correct_word
    101: {
        "section": "Слова",
        "title": "Слово в пропуске",
        "kind": "single",
        "question": "Какое слово подходит по смыслу?",
        "passage": "We crossed a river and found a hidden cave. What an exciting ___!",
        "choices": ["address", "adventure", "umbrella"],
        "solution": "b",
        "explanation": (
            "What an exciting adventure! — Какое захватывающее приключение! "
            "Address — адрес, umbrella — зонт."
        ),
    },
    # words.find_the_odd_word
    102: {
        "section": "Слова",
        "title": "Лишнее слово",
        "kind": "single",
        "question": "Какое слово не относится к теме «Путешествия»?",
        "choices": ["suitcase", "luggage", "kitchen", "arrival"],
        "solution": "c",
        "explanation": (
            "Kitchen — кухня. Остальные слова связаны с поездкой. "
            "Suitcase — чемодан, luggage — багаж, arrival — прибытие."
        ),
    },
    # words.make_pairs
    103: {
        "section": "Слова",
        "title": "Слова и переводы",
        "kind": "pairs",
        "question": "Подбери перевод к каждому слову. Используй каждый перевод один раз.",
        "words": ["holiday", "bookstore", "family", "hotel", "souvenir"],
        "choices": ["семья", "сувенир", "гостиница", "отпуск", "книжный магазин"],
        "solution": ["d", "e", "a", "c", "b"],
        "explanation": (
            "Holiday — отпуск, bookstore — книжный магазин, family — семья, "
            "hotel — гостиница, souvenir — сувенир."
        ),
    },
    # words.enter_a_word
    104: {
        "section": "Слова",
        "title": "Перевод слова",
        "kind": "text",
        "question": "Как по-английски «бизнес, дело»? В слове восемь букв, первая — b.",
        "solution": ["business"],
        "explanation": "Business — бизнес, дело. To start a business — открыть своё дело.",
    },
    # grammar.correct_an_error
    105: {
        "section": "Грамматика",
        "title": "Ошибка в предложении",
        "kind": "text",
        "question": "Исправь ошибку в Past Continuous. Напиши предложение целиком.",
        "passage": "We was waiting for the train when it started to snow.",
        "solution": ["We were waiting for the train when it started to snow."],
        "explanation": (
            "We were waiting for the train when it started to snow. "
            "С местоимением we в Past Continuous нужна форма were и глагол с окончанием -ing."
        ),
    },
    # grammar.choose_the_correct
    106: {
        "section": "Грамматика",
        "title": "Действие сейчас",
        "kind": "single",
        "question": "Как сказать «Она сейчас фотографирует мост» в Present Continuous?",
        "choices": [
            "She is taking a photo of the bridge now.",
            "She taking a photo of the bridge now.",
            "She is take a photo of the bridge now.",
        ],
        "solution": "a",
        "explanation": (
            "She is taking a photo of the bridge now. "
            "Действие происходит прямо сейчас, поэтому после she ставим is и форму taking."
        ),
    },
    # grammar.put_into_the_correct_form
    107: {
        "section": "Грамматика",
        "title": "Условное предложение",
        "kind": "text",
        "question": (
            "Поставь глаголы rain и stay в нужную форму в условном предложении первого типа. "
            "Напиши предложение целиком."
        ),
        "passage": "If it ___ tomorrow, we ___ at home.",
        "solution": [
            "If it rains tomorrow, we will stay at home.",
            "If it rains tomorrow, we'll stay at home.",
        ],
        "explanation": (
            "If it rains tomorrow, we will stay at home. "
            "После if используем Present Simple (rains), а для результата — will stay."
        ),
    },
    # reading.choose_the_best_headline
    108: {
        "section": "Чтение",
        "title": "Заголовок к тексту",
        "kind": "single",
        "question": "Прочитай текст и выбери самый подходящий заголовок.",
        "passage": (
            "On Friday, our local cinema showed a silent movie. Just before the lights went out, "
            "three musicians walked on stage. They played live as we watched the film. "
            "It felt like going to a concert and the cinema at the same time."
        ),
        "choices": [
            "A Concert After the Movie",
            "A Silent Movie with Live Music",
            "A Movie About Three Musicians",
        ],
        "solution": "b",
        "explanation": (
            "A Silent Movie with Live Music — немой фильм с живой музыкой. "
            "Фраза «as we watched the film» подсказывает, что музыканты играли во время сеанса."
        ),
    },
    # reading.choose_the_correct_statements
    109: {
        "section": "Чтение",
        "title": "Верные утверждения",
        "kind": "multiple",
        "question": "Прочитай текст и отметь все верные утверждения.",
        "passage": (
            "Although Maya had trained as an engineer, she was working as a maths teacher "
            "when a bus driver suggested redesigning the school bus route. Instead of hiring "
            "a consultant, Maya asked her pupils to map the stops. Their plan cut the journey "
            "by fifteen minutes."
        ),
        "choices": [
            "Maya had studied engineering.",
            "Maya was working as a bus driver at the time.",
            "A consultant mapped the stops.",
            "The idea of changing the route came from a driver.",
            "The pupils helped shorten the journey by a quarter of an hour.",
        ],
        "solution": ["a", "d", "e"],
        "explanation": (
            "Майя училась на инженера и преподавала математику. "
            "Водитель предложил изменить маршрут, а ученики сократили поездку на четверть часа."
        ),
    },
    # writing.translation_task
    110: {
        "section": "Письмо",
        "title": "Перевод предложения",
        "kind": "text",
        "question": "Переведи предложение на английский.",
        "passage": "Наш пункт назначения — Лондон.",
        "translation": True,
        # Знакомые варианты проходят без сети. Остальные проверяем по смыслу.
        "solution": [
            "Our destination is London.", "Our destination's London.", "London is our destination.",
            "We're heading to London.", "We're going to London.", "London is where we're going.",
        ],
        "explanation": "Можно передать тот же смысл своими словами.",
    },
    # writing.write_short_text
    111: {
        "section": "Письмо",
        "title": "Рассказ о хобби",
        "kind": "writing",
        "question": "Ответь на вопрос по-английски. Напиши от 20 до 40 слов.",
        "passage": "What is your favourite hobby, and how did you get started?",
        "min_words": 20,
        "max_words": 40,
        "explanation": (
            "Сравни свой рассказ с примером. «My favourite hobby is taking photos of birds. "
            "I started last summer when my grandfather gave me his old camera and took me to the park.»"
        ),
    },
}
