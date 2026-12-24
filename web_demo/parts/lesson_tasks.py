"""Преобразование урока Миланы в упражнения сайта. Эталоны остаются на сервере."""
import re
from string import ascii_lowercase
from unicodedata import normalize as unicode_normalize

from parts import checking
from parts.word_store import word_key


def _require(ok):
    if not ok:
        raise ValueError("Invalid exercise data.")


def _text(value, limit=500):
    _require(isinstance(value, str) and 0 < len(value) <= limit)
    value = " ".join(value.split())
    _require(value and value.isprintable())
    return value


def _topic(value):
    name = _text(_text(value, 120).replace("_", " ").strip(" .\"“”"))
    _require(re.search("[a-zA-Z]", name) and not re.match(r"lesson\s*:", name, re.I))
    return name[0].upper() + name[1:]


def _word(value):
    word = _text(value, 100).casefold()
    _require(re.fullmatch(r"[a-z]+(?:[ '’-][a-z]+)*", word))
    return word


def is_hidden_word(word, hidden):
    # В словарь выделенное слово попадает с прямым апострофом.
    return word_key(word.strip()) in hidden


def _items(values, count, clean=_text):
    _require(isinstance(values, list) and len(values) == count)
    items = [clean(v) for v in values]
    _require(len({v.casefold() for v in items}) == count)
    return items


def _index(value, count):
    # В Python отрицательные индексы и bool тоже обращаются к элементам списка.
    _require(type(value) is int and 0 <= value < count)
    return value


def _goal(kind, key, display):
    return {"item_type": kind, "key": key, "display": display}


def _task(activity, kind, title, question, solution, goals, **fields):
    return dict(section_label=activity.capitalize(), activity_type=activity, kind=kind,
                title=title, question=question, solution=solution, goals=goals, **fields)


def _keep_explanation(task, name, data):
    # Необязательный разбор может отсутствовать или не относиться к заданию.
    # Не теряем само упражнение и не переносим в него произвольные поля модели.
    if name == "find_the_odd_word":
        material = [task["goals"][0]["key"], task["goals"][0]["display"]]
    elif name == "correct_the_mistake":
        material = [task["passage"], task["solution"]]
    elif name == "choose_the_correct_sentence":
        material = task["choices"]
    else:
        return
    field = "error_explanation" if name == "correct_the_mistake" else "explanation"
    try:
        reason = _text(data.get(field))
    except ValueError:
        return
    if re.search(r"[<>]|https?://|www\.", reason, re.I):
        return

    def words(text):
        return set(re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)*", text.casefold().replace("’", "'")))

    # Просим цитировать слово из задания. Совпадение не гарантирует верность правила.
    if words(reason) & words(" ".join(material)):
        task["explanation"] = reason


def _adapt(name, data, topic, grammar, glossary):
    _require(isinstance(data, dict))
    theme = [_goal("topic", topic.casefold().replace(" ", "_"), topic)]
    rule = [_goal("grammar", grammar.casefold().replace(" ", "_"), grammar)]

    if name in ("choose_the_correct_word", "find_the_odd_word"):
        gap = name == "choose_the_correct_word"
        choices = _items(data["words"], 3 if gap else 4, _word)
        i = _index(data["answer"], len(choices))
        key = choices[i]
        if gap:
            _require(_word(data.get("target_word", key)) == key)
            sentence = _text(data["sentence"])
            _require(re.search(r"_{2,}", sentence))
            return _task("vocabulary", "single", "Fill in the gap", "Which word fits the gap?",
                         ascii_lowercase[i], [_goal("word", key, glossary[key])],
                         passage=sentence, choices=choices)
        # Лишнее слово может не входить в словарь текущего урока.
        translation = glossary.get(key)
        if translation is None:
            translations = data["translation"]
            _require(isinstance(translations, list) and len(translations) == len(choices))
            translation = _text(translations[i], 250)
        return _task("vocabulary", "single", "Odd one out", f"Which word doesn’t fit the theme “{topic}”?",
                     ascii_lowercase[i], [_goal("word", key, translation)], choices=choices)

    if name == "make_pairs":
        indices = data["answer"]
        _require(isinstance(indices, list) and len(indices) in (4, 5))
        n = len(indices)
        _require(sorted(_index(i, n) for i in indices) == list(range(n)))
        words = _items(data["words"], n, _word)
        translations = _items(data["translation"], n, lambda t: _text(t, 250))
        _require(all(glossary[word].casefold() == translations[i].casefold()
                     for word, i in zip(words, indices)))
        return _task("vocabulary", "pairs", "Word matching", "Match each word to its translation.",
                     [ascii_lowercase[i] for i in indices], [_goal("word", w, glossary[w]) for w in words],
                     words=words, choices=translations)

    if name == "correct_the_mistake":
        sentence = _text(data["sentence_with_error"])
        correct = _text(data["correct_sentence"])
        _require(_sentence(sentence) != _sentence(correct) and re.search("[a-zA-Z]", correct))
        return _task("grammar", "text", "Correct the sentence",
                     f"Fix the mistake and rewrite the whole sentence. Focus on {grammar.lower()}.",
                     correct, rule, passage=sentence)

    if name == "choose_the_correct_sentence":
        return _task("grammar", "single", grammar, "Which sentence is grammatically correct?",
                     ascii_lowercase[_index(data["answer"], 3)], rule,
                     choices=_items(data["sentences"], 3))

    if name == "choose_the_best_headline":
        return _task("reading", "single", "Choose a title", "Which title best fits the passage?",
                     ascii_lowercase[_index(data["correct_headline_index"], 4)], theme,
                     choices=_items(data["headlines"], 4), passage=_text(data["text"], 1800))

    if name == "choose_the_correct_statements":
        flags = data["answers"]
        _require(isinstance(flags, list) and len(flags) == 5
                 and all(type(v) is int and v in (0, 1) for v in flags) and sum(flags) in (2, 3))
        return _task("reading", "multiple", "True statements", "Select all the true statements.",
                     [ascii_lowercase[i] for i, v in enumerate(flags) if v], theme,
                     choices=_items(data["statements"], 5), passage=_text(data["text"], 1800))

    if name == "translate_sentence":
        source = _text(data["russian_sentence"])
        target = _text(data["correct_english"])
        _require(re.search("[А-Яа-яЁё]", source) and re.search("[a-zA-Z]", target))
        return _task("writing", "text", "Translate a sentence", "Translate this sentence into English.",
                     target, theme, passage=source)

    if name == "write_about_topic":
        return _task("writing", "writing", "Short writing", f"Write 20–40 words in English about {topic.lower()}.",
                     _text(data["example_text"], 1000), theme,
                     passage=_text(data["task"], 1000), min_words=20, max_words=40)

    raise ValueError("Unknown exercise.")


def normalize(raw):
    """Отбрасываем непригодные задания до выдачи устойчивых номеров урока."""
    _require(isinstance(raw, dict) and isinstance(raw.get("exercises"), list))
    topic = _topic(raw.get("vocab_topic"))
    grammar = _topic(raw.get("grammar_topic"))
    level = _text(raw.get("level"), 2).upper()
    _require(re.fullmatch("[ABC][12]", level) and isinstance(raw.get("words"), list))
    glossary = {}
    for pair in raw["words"]:
        if isinstance(pair, dict):
            try:
                glossary.setdefault(_word(pair.get("word")), _text(pair.get("translation"), 250))
            except ValueError:
                continue
    _require(0 < len(glossary) <= 7)
    tasks, seen = [], set()
    for entry in raw["exercises"]:
        if not isinstance(entry, dict):
            continue
        name = entry.get("type")
        if not isinstance(name, str) or name in seen:
            continue
        try:
            task = _adapt(name, entry.get("data"), topic, grammar, glossary)
        except (ValueError, KeyError):
            continue
        _keep_explanation(task, name, entry["data"])
        seen.add(name)
        tasks.append(dict(task, exercise_id=len(tasks) + 1))
    if len(tasks) < 4 or len({t["activity_type"] for t in tasks}) < 2:
        raise ValueError("Too few usable activities.")
    return {"topic": topic, "grammar": grammar, "level": level, "exercises": tasks,
            "words": [{"word": word, "translation": tr} for word, tr in glossary.items()]}


def _is_translation(task):
    # Эти два поля есть и в ранее сохранённых уроках. Номер задания может меняться.
    return task["kind"] == "text" and task["activity_type"] == "writing"


def public(task):
    fields = ("exercise_id", "section_label", "kind", "title", "question", "passage",
              "words", "min_words", "max_words")
    view = {key: task[key] for key in fields if key in task}
    if _is_translation(task):
        view["translation"] = True
    if "choices" in task:
        view["choices"] = [{"id": key, "text": value}
                           for key, value in zip(ascii_lowercase, task["choices"])]
    return view


def _sentence(value):
    value = unicode_normalize("NFKC", value).casefold().replace("’", "'")
    value = re.sub(r"\bwon't\b", "will not", value)
    value = re.sub(r"\b(can't|cannot)\b", "can not", value)
    value = re.sub(r"n't\b", " not", value)
    for ending, expanded in (("'m", "am"), ("'re", "are"), ("'ve", "have"), ("'ll", "will")):
        value = re.sub(ending + r"\b", " " + expanded, value)
    return " ".join(re.findall(r"[^\W_]+(?:'[^\W_]+)*", value))


def _text_hint(given, expected, sample):
    # Сравниваем после тех же замен, что при зачёте. Цитируем исходный образец
    # с заглавными буквами и сокращениями (например, didn't даёт два слова).
    left, right = given.split(), expected.split()
    offset = next((i for i, (a, b) in enumerate(zip(left, right)) if a != b), min(len(left), len(right)))
    if offset == len(right):
        return "Check for extra words at the end of the sentence."
    words = sample.split()
    for i, word in enumerate(words):
        offset -= len(_sentence(word).split())
        if offset < 0:
            phrase = " ".join(words[max(0, i - 2):i + 1])
            return f'Compare your wording with this part of the example — “{phrase}”'
    return "Check the spelling and word order."


def _choice_hint(task, answer):
    if task.get("explanation"):
        return task["explanation"]
    if task["kind"] == "multiple":
        for key in answer:
            if key not in task["solution"]:
                statement = task["choices"][ascii_lowercase.index(key)]
                return f'The passage does not support “{statement}”'
        return "Your selections are true. Look for another statement supported by the passage."
    if task["activity_type"] == "vocabulary":
        meaning = task["goals"][0]["display"]
        return f'Look for the word that means “{meaning}”.'
    if task["activity_type"] == "grammar":
        return f'Compare the sentences again. Which one follows the rule for {task["title"]}?'
    return "Which title covers the main idea of the whole passage? Compare the beginning and the ending."


def check(task, answer, *, ai_check=False):
    """В грамматике решение принимает Tester. Пояснение запрашивается после записи попытки."""
    kind, solution = task["kind"], task["solution"]
    number, activity = task["exercise_id"], task["activity_type"]
    if ai_check and kind != "writing" and not _is_translation(task):
        raise ValueError("This exercise does not support AI checks.")
    if kind in ("text", "writing"):
        if not isinstance(answer, str) or len(answer) > 1000 or not _sentence(answer):
            raise ValueError("Enter an answer.")
    else:
        keys = set(ascii_lowercase[:len(task["choices"])])
        chosen = [answer] if kind == "single" else answer
        if not (isinstance(chosen, list) and 0 < len(chosen) <= len(keys)
                and all(isinstance(v, str) and v in keys for v in chosen)
                and len(set(chosen)) == len(chosen)):
            raise ValueError("Check your selection.")
        if kind == "pairs" and len(chosen) != len(keys):
            raise ValueError("Match each word to a translation.")

    if kind == "writing":
        from parts.answer_feedback import writing
        correct, feedback = writing(number, task, answer, ai_check=ai_check)
    elif kind == "text":
        given, expected = _sentence(answer), _sentence(solution)
        if _is_translation(task):
            given, expected = (re.sub(r"\bin the (morning|evening|afternoon)s\b", r"in the \1", t)
                               for t in (given, expected))
        correct = checking.exact(number, activity, given, expected, normalizer=str)
        feedback = "Correct!"
        if not correct and _is_translation(task):
            from parts.answer_feedback import translation
            correct, feedback = translation(task["passage"], solution, answer, ai_check=ai_check)
        elif not correct:
            feedback = "Try again. " + (task.get("explanation") or _text_hint(given, expected, solution))
    elif kind == "pairs":
        correct, count = checking.pairs(number, answer, solution)
        matched = [a == b for a, b in zip(answer, solution)]
        feedback = f"{count} of {len(solution)} pairs match."
        if not correct:
            wrong = [word for word, ok in zip(task["words"], matched) if not ok]
            feedback += " Check these words again — " + ", ".join(wrong) + "."
    else:
        compare = checking.choices if kind == "multiple" else checking.exact
        correct = compare(number, activity, answer, solution)
        feedback = "Correct!" if correct else "Try again. " + _choice_hint(task, answer)

    # Для пар сохраняем результат каждого слова отдельно, даже при частичном успехе.
    observations = [dict(goal, is_correct=matched[i] if kind == "pairs" else correct)
                    for i, goal in enumerate(task["goals"])]
    return {"correct": correct, "feedback": feedback, "activity_type": task["activity_type"],
            "observations": observations}
