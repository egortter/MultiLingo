"""Локальная демонстрация. Не обращается к сайту, аккаунту ученика или к модели."""
import argparse
import csv
import json
import random
import re
import sqlite3
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIBRARY = HERE.parents[1] / "web_demo" / "static" / "grammar"
LEVELS = ("A1", "A2", "B1", "B2", "C1", "C2")


def load():
    with (LIBRARY / "spotlight9.csv").open(encoding="utf-8", newline="") as stream:
        index = list(csv.DictReader(stream))
    tasks = json.loads((LIBRARY / "practice.json").read_text(encoding="utf-8"))
    return index, tasks


def pick(items, level, *, skill=None, exclude=(), count=1, mode="approved", rng=None):
    """Отобрать без повторений. При нехватке вернуть меньше, сохранив фильтры."""
    if mode not in ("approved", "reference", "draft") or level not in LEVELS or count < 1:
        raise ValueError("Проверь уровень, режим и число заданий.")
    blocked = set(exclude)
    suitable = {}
    for item in items:
        if item.get("status") != mode or item["id"] in blocked:
            continue
        if mode == "approved":
            if item.get("reuse") not in ("original", "cleared"):
                continue
            actual = item.get("reviewed_level")
        else:
            actual = item["estimated_level"]
        if actual != level or (skill is not None and skill != item["skill_id"]):
            continue
        suitable.setdefault(item["id"], item)
    return (rng or random).sample(list(suitable.values()), min(count, len(suitable)))


def location(row):
    return (f"Модуль {row['module']} · {row['section']} · с. {row['book_page']}, "
            f"№{row['exercise']} (PDF {row['pdf_page']}) · "
            f"теория {row['theory']} (PDF {row['theory_pdf']})")


def search(db, query, limit):
    words = re.findall(r"[^\W_]+", query, re.UNICODE)
    if not words:
        return []
    tokens = " AND ".join('"' + word + '"' for word in words)
    with closing(sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        return conn.execute(
            "SELECT pdf_page, printed, section, snippet(page_search,3,'[',']',' … ',16) "
            "FROM page_search WHERE page_search MATCH ? "
            "ORDER BY CASE WHEN printed LIKE 'GR%' THEN 0 ELSE 1 END, rank, pdf_page LIMIT ?",
            (tokens, limit)).fetchall()


def run():
    parser = argparse.ArgumentParser(description="Справочник упражнений Spotlight 9 и пробные задания.")
    parser.add_argument("--level", choices=LEVELS, help="Оценка сложности упражнения")
    parser.add_argument("--skill", help="Код навыка из spotlight9.csv")
    parser.add_argument("--exclude", nargs="*", default=[], help="Недавние номера вида ml-01 или spot9-gc1-3")
    parser.add_argument("--count", type=int, default=1)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--practice", action="store_true", help="Пробные авторские задания со сверкой ответа")
    group.add_argument("--search", help="Найти слова в локально распознанных страницах")
    parser.add_argument("--db", type=Path, default=HERE / "spotlight9.sqlite3")
    args = parser.parse_args()
    if args.count < 1:
        parser.error("Нужно положительное число заданий или страниц.")
    if args.search is not None:
        if args.level or args.skill or args.exclude:
            parser.error("Для поиска по страницам нужны только текст, --db и --count.")
        if not args.db.is_file():
            parser.error("Поиск требует локальную базу с текстом. В репозитории её нет.")
        rows = search(args.db, args.search, args.count)
        for page, printed, section, fragment in rows:
            print(f"PDF {page} · {printed} · {section}\n{' '.join(fragment.split())}\n")
        if not rows:
            print("По этим словам нет совпадений. В распознанном тексте возможны ошибки.")
        return
    if not args.level:
        parser.error("Укажи --level, например --level B1.")
    index, tasks = load()
    refs = {r["id"]: r for r in index}
    chosen = pick(tasks if args.practice else index, args.level, skill=args.skill,
                  exclude=args.exclude, count=args.count, mode="draft" if args.practice else "reference")
    if len(chosen) < args.count:
        print(f"Доступно {len(chosen)} из {args.count}. Уровень и тему не меняю.")
    for item in chosen:
        source = refs[item["reference"]] if args.practice else item
        print(f"\n{item['id']} · {args.level} (оценка) · {item['skill_id']}\n{location(source)}")
        if not args.practice:
            print(source["label"])
            continue
        print("Пробное задание · " + item["question"] + "\n" + item["passage"])
        for n, option in enumerate(item["choices"], 1):
            print(n, option)
        while True:
            try:
                reply = input("Ответ 1–3, ? — подсказка, q — выход: ").strip().lower()
            except EOFError:
                return
            if reply == "q":
                return
            if reply == "?":
                for example in item["examples"]:
                    print(example["en"].replace("*", ""), "—", example["ru"])
                print(item["hint"])
            elif reply in ("1", "2", "3"):
                correct = int(reply) - 1 == item["answer"]
                print("Верно. " + item["why"] if correct else item["feedback"][int(reply) - 1])
                if correct:
                    break


if __name__ == "__main__":
    run()
