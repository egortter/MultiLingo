"""Rebuild the six student PDFs from the same ordered questions as the web API.

Run from the repository root with reportlab and fonttools[woff] installed.
"""
from io import BytesIO
import json
from pathlib import Path
import sys
from urllib.parse import urlencode

from fontTools.ttLib import TTFont as Font
from fontTools.varLib.instancer import instantiateVariableFont
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

WEB = Path(__file__).resolve().parents[1] / "web_demo"
sys.path.insert(0, str(WEB))
from parts.textbook_sources import PER_PAGE, workbook_link

INK, GRAY, LINE = "#282344", "#575370", "#dcdbea"
WIDTH, HEIGHT = A4
PALETTE = {"A1": "#ffebaa", "A2": "#ffe0d2", "B1": "#d3f5e5", "B2": "#dcedff",
           "C1": "#e6dfff", "C2": "#f8deeb"}
MARGIN = 35
ROW = (HEIGHT - 183) / PER_PAGE


def font(name, weight):
    f = Font(WEB / "static/assets/onest-latin.woff2", recalcTimestamp=False)
    instantiateVariableFont(f, {"wght": weight}, inplace=True)
    for record in f["name"].names:
        if record.nameID == 6:
            record.string = ("Onest-" + name).encode(record.getEncoding())
    f.flavor = None
    data = BytesIO()
    f.save(data)
    data.seek(0)
    pdfmetrics.registerFont(TTFont(name, data))
    return set(f.getBestCmap())


def wrap(text, size, width):
    lines = []
    for paragraph in text.splitlines():
        line = ""
        for word in paragraph.split():
            more = (line + " " + word).strip()
            if pdfmetrics.stringWidth(more, "Book", size) > width:
                if not line:
                    raise ValueError(word)
                lines.append(line)
                line = word
            else:
                line = more
        lines.append(line)
    return lines


def draw_page(c, level, rows, page, total, alphabet):
    def text(x, top, value, size, style="Book", color=INK, right=False):
        assert all(ord(ch) in alphabet for ch in value), value
        c.setFillColor(HexColor(color))
        c.setFont(style, size)
        w = pdfmetrics.stringWidth(value, style, size)
        assert 0 < x - (w if right else 0) and x + (0 if right else w) < WIDTH, value
        c.drawString(x - w if right else x, HEIGHT - top, value)

    def bar(x, top, width, height, radius, color):
        c.setFillColor(HexColor(color))
        c.roundRect(x, HEIGHT - top - height, width, height, radius, stroke=0, fill=1)

    def line(top):
        c.setStrokeColor(HexColor(LINE))
        c.setLineWidth(.8)
        c.line(MARGIN, HEIGHT-top, WIDTH-MARGIN, HEIGHT-top)

    tint = PALETTE[level]
    key = f"{level}-{page}"
    c.bookmarkPage(key)
    c.addOutlineEntry(f"Exercises {rows[0][0]}–{rows[-1][0]}", key)
    bar(MARGIN, 26, WIDTH - 2*MARGIN, 81, 16, tint)
    text(53, 50, "MultiLingo   /   English", 11, "Strong")
    text(52, 83, "Textbook practice", 25, "Strong")
    bar(WIDTH-122, 42, 69, 49, 13, INK)
    text(WIDTH-105, 75, level, 23, "Strong", "#ffffff")
    text(MARGIN, 129, "Choose one answer for each question. Circle A, B or C.", 11, "Book", GRAY)
    for index, (num, q) in enumerate(rows):
        assert workbook_link(level, num)["page"] == page
        top = 143 + index * ROW
        line(top)
        bar(MARGIN, top+15, 32, 24, 8, tint)
        text(MARGIN+7, top+31, f"{num:02d}", 11, "Strong")
        x = MARGIN + 43
        text(x, top+32, q["title"], 14, "Strong")
        text(WIDTH-MARGIN, top+31, q["activity"].capitalize(), 9.5, "Book", GRAY, True)
        url = "https://english.elcyan.online/textbook.html?" + urlencode(dict(level=level, exercise=q["id"]))
        c.linkURL(url, (x, HEIGHT-top-40, WIDTH-118, HEIGHT-top-14), relative=0)
        size = 11.5
        width = WIDTH - MARGIN - x
        for size in (11.5, 11, 10.5, 10):
            questions = wrap(q["question"], size, width)
            horizontal = all(pdfmetrics.stringWidth(v, "Book", size) < width/3-26 for v in q["choices"])
            col = width / 3 if horizontal else width
            options = [wrap(v, size, col-26) for v in q["choices"]]
            lines = len(questions) + (1 if horizontal else sum(map(len, options)))
            if 49 + lines*(size+4) + (0 if horizontal else 6) <= ROW-9:
                break
        else:
            raise ValueError("Too many lines for " + q["id"])
        y = top + 55
        for part in questions:
            text(x, y, part, size)
            y += size + 4
        y += 9
        for j, lines in enumerate(options):
            ax = x + j*col if horizontal else x
            text(ax, y, "ABC"[j], size, "Strong", "#355c52")
            for part in lines:
                text(ax+20, y, part, size)
                if not horizontal:
                    y += size+4
            if not horizontal:
                y += 2
        assert y <= top + ROW+5, q["id"]

    line(HEIGHT-40)
    text(MARGIN, HEIGHT-21, "MultiLingo   /   Select a title to practise online", 9, "Book", GRAY)
    text(WIDTH-MARGIN, HEIGHT-21, f"{level}     {page} / {total}", 9.5, "Strong", INK, True)
    c.showPage()


def main():
    alphabet = font("Book", 450) & font("Strong", 740)
    tasks = json.loads((WEB / "parts/textbook_tasks.json").read_text(encoding="utf-8"))
    for level in PALETTE:
        rows = list(enumerate((t for t in tasks if t["level"] == level), 1))
        pages = (len(rows) + PER_PAGE - 1) // PER_PAGE
        pdf = WEB / "static" / f"workbook-{level}.pdf"
        c = Canvas(str(pdf), pagesize=A4, invariant=1, pageCompression=1)
        c.setTitle("MultiLingo English " + level + " · Textbook practice")
        c.setAuthor("MultiLingo")
        for i in range(pages):
            draw_page(c, level, rows[i*PER_PAGE:(i+1)*PER_PAGE], i+1, pages, alphabet)
        c.save()
        print(level, len(rows), pages, pdf.stat().st_size)


if __name__ == "__main__":
    main()
