"""Проверка без побочных записей. Результат сохраняет обработчик сайта."""
from pathlib import Path
import re
import sys
from unicodedata import normalize as unicode_normalize

# При запуске из web_demo корень репозитория не входит в путь поиска.
root = str(Path(__file__).resolve().parents[2])
sys.path.insert(0, root)
try:
    from tester import Tester
finally:
    sys.path.pop(0)


def normalize_sentence(value):
    value = unicode_normalize("NFKC", value).casefold().replace("’", "'")
    value = re.sub(r"\bwon't\b", "will not", value)
    value = re.sub(r"\b(can't|cannot)\b", "can not", value)
    value = re.sub(r"n't\b", " not", value)
    for ending, expanded in (("'m", "am"), ("'re", "are"), ("'ve", "have"), ("'ll", "will")):
        value = re.sub(ending + r"\b", " " + expanded, value)
    return " ".join(re.findall(r"[^\W_]+(?:'[^\W_]+)*", value))


def exact(number, activity, answer, expected, *, normalizer=None):
    result = Tester().check_exact_string(number, activity, answer, expected, normalizer=normalizer)
    return result["observations"][0]["is_correct"]


def choices(number, activity, answer, expected):
    # В множественном выборе порядок галочек не влияет на результат.
    return exact(number, activity, "".join(sorted(answer)), "".join(sorted(expected)))


def pairs(number, answer, expected):
    # Идентификатор слева — позиция слова. Повторяющиеся переводы не склеиваются.
    result = Tester().check_pairs(number, "vocabulary", enumerate(answer), enumerate(expected))
    return result["observations"][0]["is_correct"], int(result["score"])
