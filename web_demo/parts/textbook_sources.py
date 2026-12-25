"""Page references verified against specific editions, never title searches."""
import json
from pathlib import Path
import re
from urllib.parse import urlsplit


BOOKS = json.loads(Path(__file__).with_name("textbook_editions.json").read_text(encoding="utf-8"))


def source_link(task):
    book = BOOKS[task["book"]]
    sheet = task["pdf_page"]
    page, item = task["book_page"], task["item"]
    url = urlsplit(book["url"])
    if (url.scheme != "https" or not url.netloc or url.fragment or not item.strip()
            or type(sheet) is not int or not 1 <= sheet <= book["sheets"]
            or not re.fullmatch(r"[a-f0-9]{64}", book["sha256"])
            or type(task["original_choices"]) is not bool):
        raise ValueError(f"Invalid source in {task['id']}")
    where = f"p. {page}" if page else f"PDF p. {sheet}"
    return dict(kind="page", label=f"{book['short']} · {where} · {item}",
                url=f"{book['url']}#page={sheet}", title=book["title"], sheet=sheet,
                author=book["author"], license=book.get("license"), license_url=book.get("license_url"),
                notice=book.get("notice"), original_choices=task["original_choices"],
                analysis=task["book"] == "advanced2")
