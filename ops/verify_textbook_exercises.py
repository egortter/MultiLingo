"""Recheck the downloaded editions without sending books or student data anywhere.

Usage: python ops/verify_textbook_exercises.py /path/to/editions
Each PDF is read from <directory>/<edition id>/book.pdf. Requires pypdfium2.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import unicodedata

import pypdfium2 as pdf


PARTS = Path(__file__).resolve().parents[1] / "web_demo" / "parts"


def normalize(value):
    # Ignore line wraps, blank lengths, punctuation, ligatures and hyphenation.
    return re.sub("[^a-z0-9]", "", unicodedata.normalize("NFKC", value).casefold())


def verify(directory):
    books = json.loads((PARTS / "textbook_editions.json").read_text(encoding="utf-8"))
    rows = json.loads((PARTS / "textbook_tasks.json").read_text(encoding="utf-8"))
    if set(books) != {row["book"] for row in rows}:
        raise ValueError("Edition list does not match the bank")
    counts = Counter()
    for key, book in books.items():
        path = directory / key / "book.pdf"
        if hashlib.sha256(path.read_bytes()).hexdigest() != book["sha256"]:
            raise ValueError(f"{key}: file differs from the checked edition")
        pages = {}
        doc = pdf.PdfDocument(path)
        try:
            if len(doc) != book["sheets"]:
                raise ValueError(f"{key}: wrong page count")
            for row in (item for item in rows if item["book"] == key):
                sheet = row["pdf_page"]
                if not 1 <= sheet <= len(doc):
                    raise ValueError(row["id"])
                if key == "spot9":
                    # Scanned edition. These specific printed pages were inspected by eye.
                    if {94: "95", 145: "147", 146: "148"}.get(sheet) != row["book_page"]:
                        raise ValueError(row["id"])
                    counts["requires visual check"] += 1
                    continue
                if sheet not in pages:
                    page = doc[sheet - 1]
                    pages[sheet] = normalize(page.get_textpage().get_text_range())
                    page.close()
                prompt = normalize(row["question"])
                if not prompt or prompt not in pages[sheet]:
                    raise ValueError(f"{row['id']}: text missing on PDF page {sheet}")
                counts["text matched"] += 1
        finally:
            doc.close()
        print(key, sum(r["book"] == key for r in rows), "items")
    print(dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    verify(parser.parse_args().directory)
