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
    # In the standalone demo the tester prints the learner's input without a callback.
    tester = Tester(db_save_callback=lambda _: None)
    clean = normalizer or str
    result = tester.check_exact_string(number, activity, clean(answer), clean(expected))
    return result["observations"][0]["is_correct"]
