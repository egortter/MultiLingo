"""Запуск из корня проекта через python -m cloud_ru."""
import argparse
import getpass
import json
import os
import warnings

from . import CloudError, ask, check_price, examples, access
from .client import MODEL


EXAMPLES = {
    "sentences": lambda: examples.sentences("station"),
    "translate": lambda: examples.translate("ticket", "I bought a train ticket."),
    "related": lambda: examples.related("cold", "The water is cold."),
    "exercise": lambda: examples.exercise("At a café", ["tea", "cup"]),
    "speaking": lambda: examples.speaking("Buying a train ticket"),
    "feedback": lambda: examples.feedback("She go to school every day."),
    "clue": lambda: examples.clue("cat"),
    "next": lambda: examples.next_topic(["music"], ["past simple"]),
}


def main():
    parser = argparse.ArgumentParser(description="GigaChat 708B через Cloud.ru")
    parser.add_argument("--direct", action="store_true", help="ввести свой ключ Cloud.ru")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--status", action="store_true", help="проверить связь с учебным сервером без генерации")
    group.add_argument("--price", action="store_true", help="проверить цены без ключа")
    group.add_argument("--demo", action="store_true", help="пример без сети и ключа")
    group.add_argument("--example", choices=EXAMPLES, help="запустить один пример")
    group.add_argument("--prompt", help="отправить свой учебный запрос")
    args = parser.parse_args()

    if args.demo:
        task = examples.SAMPLE
        print(task["question"])
        for choice in task["choices"]:
            print(choice, "→", examples.check_answer(task, choice)[1])
        return
    if args.status:
        print(access.request())
        return
    if args.price:
        check_price()
        print(MODEL, "— вход и выход по нулевой цене в публичном каталоге.")
        return

    if args.direct and not os.getenv("CLOUD_RU_API_KEY", "").strip():
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            try:
                key = getpass.getpass("Вставь Key Secret Cloud.ru (ввод скрыт) и нажми Enter: ")
            except (getpass.GetPassWarning, EOFError):
                raise CloudError("Скрытый ввод недоступен. Запусти команду в терминале.") from None
        if not key.strip():
            raise CloudError("Для --direct нужен личный ключ Cloud.ru.")
        os.environ["CLOUD_RU_API_KEY"] = key.strip()

    if args.prompt is not None:
        result = ask(args.prompt)
    else:
        result = EXAMPLES[args.example or "sentences"]()
    print(json.dumps(result, indent=2, ensure_ascii=False) if isinstance(result, dict) else result)


if __name__ == "__main__":
    try:
        main()
    except (CloudError, ValueError) as error:
        raise SystemExit(str(error))
    except KeyboardInterrupt:
        raise SystemExit("Отменено.")
