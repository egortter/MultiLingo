"""Link adaptations to the original topic or exam format, never to a shop."""
import re


# Spotlight 9 (2010). Viewer indices differ from the printed page numbers.
_SPOTLIGHT = "https://edu.tatar.ru/upload/storage/org6297/files/Spotlight_9_SB_compressed.pdf"
_CUNY = "https://s3.amazonaws.com/files.commons.gc.cuny.edu/wp-content/blogs.dir/39475/files/2025/"
# URL, last PDF page, offset from the cited page to the PDF viewer's page.
_PDFS = {
    "esol": (
        "https://openlibrary-repo.ecampusontario.ca/jspui/bitstream/123456789/759/3/"
        "A-Digital-Workbook-for-Beginning-ESOL-1592955106.pdf", 188, 0,
    ),
    "advanced": (_CUNY + "05/ESL115G-OER-Textbook.pdf", 123, 0),
    "worksheets": (_CUNY + "06/Full-2.pdf", 152, 0),
    # The publisher's sample has an extra cover before the numbered pages.
    "screen": ("https://www.expresspublishing.co.uk/files/OnScreenC2_new.pdf", 23, 1),
}
_HANDBOOKS = {
    "c1": "https://www.cambridgeenglish.org/Images/167804-c1-advanced-handbook.pdf",
    "c2": "https://www.cambridgeenglish.org/images/168194-c2-proficiency-teachers-handbook.pdf",
}
_AGI_SAMPLE = "https://www.cambridgeenglish.org/nl/Images/683319-advanced-grammar-in-use-4-sample.pdf"


PER_PAGE = 4


def workbook_link(level, number):
    page = (number - 1) // PER_PAGE + 1
    return dict(number=number, page=page, url=f"/workbook-{level}.pdf#page={page}")


def source_link(task):
    """Label the book location separately from the page used by a PDF viewer."""
    series, _, reference = task.get("reference", "").partition("-")
    if not reference:
        return None
    if series == "spot9":
        page = task.get("pdf_page")
        printed = task.get("book_page")
        if type(page) is not int or type(printed) is not int or not 1 <= page <= 213 or printed < 1:
            return None
        url = _SPOTLIGHT
        label = f"Spotlight 9 · p. {printed}"
    elif series == "agi":
        # The 4th edition sample alternates explanations and exercises for units 25–29.
        match = re.fullmatch(r"(2[5-9])\.([1-4])", reference)
        if not match or (match[2] == "4" and match[1] not in ("26", "27")):
            return None
        label = f"Advanced Grammar in Use · Unit {match[1]}"
        url = _AGI_SAMPLE
        page = 2 * (int(match[1]) - 24)
    elif series == "exam":
        match = re.fullmatch(r"(c[12])-([1-4])", reference)
        if not match:
            return None
        label = f"Cambridge {match[1].upper()} · Part {match[2]}"
        url = _HANDBOOKS[match[1]]
        # Cambridge's Reading and Use of English task guidance, one page per part.
        page = 11 + int(match[2])
    elif series in _PDFS:
        url, last, offset = _PDFS[series]
        match = re.search(r"\bp\. ([1-9][0-9]{0,2})\b", task.get("source", ""))
        if not match:
            return None
        title = task["source"].split(" · ")[0]
        page = int(match[1]) + offset
        if page > last:
            return None
        if series == "worksheets":
            # The book uses section numbers (e.g. 3.9.1) instead of continuous pages.
            if not re.fullmatch(r"[1-9]\d*-[1-9]\d*", reference):
                return None
            label = f"{title} · § {reference.replace('-', '.')}"
        else:
            # ESOL has six unnumbered pages before the first printed page.
            printed = page - 6 if series == "esol" else int(match[1])
            if printed < 1:
                return None
            label = f"{title} · p. {printed}"
    else:
        return None
    return dict(kind="page", url=f"{url}#page={page}", label=label, format=series == "exam")
