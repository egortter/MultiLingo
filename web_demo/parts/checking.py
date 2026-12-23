"""Проверка без побочных записей. Результат сохраняет обработчик сайта."""
from pathlib import Path
import sys

# При запуске из web_demo корень репозитория не входит в путь поиска.
root = str(Path(__file__).resolve().parents[2])
sys.path.insert(0, root)
try:
    from tester import Tester
finally:
    sys.path.pop(0)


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
