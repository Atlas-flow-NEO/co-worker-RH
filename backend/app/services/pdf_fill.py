"""Fill the company's own PDF: each placeholder is erased and the value written in its place.

« [Nom et prénom] », « ______ » and {{field}} are found with their position on the page; the rest of
the page (fonts, logo, layout, other pages) is not touched.
"""
import re

from app.services.template_blanks import BLANK, field_for, field_for_bracket

BRACKET = re.compile(r"\[([^\[\]]{2,120})\]")  # may wrap over two lines in a PDF

FIELD = re.compile(r"\{\{\s*(\w+)\s*\}\}")


def _chars(page):
    """Characters of the page in reading order with their box, size and font; lines end with '\\n'."""
    out = []
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                for ch in span["chars"]:
                    out.append((ch["c"], ch["bbox"], span["size"], span["font"], span["color"]))
            out.append(("\n", None, 0, "", 0))
    return out


def _placeholders(text: str) -> list[tuple[int, int, str]]:
    spans = [(m.start(), m.end(), m.group(1)) for m in FIELD.finditer(text)]
    taken = lambda i: any(s <= i < e for s, e, _ in spans)
    flat = lambda t: t.replace("\n", " ")
    for m in BRACKET.finditer(text):
        if not taken(m.start()):
            f = field_for_bracket(flat(text[max(0, m.start() - 120):m.start()]), flat(m.group(1)))
            if f:
                spans.append((m.start(), m.end(), f))
    for m in BLANK.finditer(text):
        if not taken(m.start()) and "_" in m.group():
            f = field_for(flat(text[max(0, m.start() - 120):m.start()]))
            if f:
                spans.append((m.start(), m.end(), f))
    return spans


def _font(name: str) -> str:
    n = (name or "").lower()
    bold = "bold" in n or "black" in n
    if "times" in n or "serif" in n and "sans" not in n or "georgia" in n or "cambria" in n:
        return "tibo" if bold else "tiro"
    if "courier" in n or "mono" in n:
        return "cobo" if bold else "cour"
    return "hebo" if bold else "helv"


def fill_pdf(source: bytes, ctx: dict) -> bytes:
    import fitz
    doc = fitz.open(stream=source, filetype="pdf")
    for page in doc:
        chars = _chars(page)
        text = "".join(c[0] for c in chars)
        writes = []
        for start, end, field in _placeholders(text):
            value = ctx.get(field)
            if value in (None, ""):
                continue
            boxes = [c for c in chars[start:end] if c[1]]
            if not boxes:
                continue
            # one rectangle per line of the placeholder
            lines: list[list] = []
            for c in boxes:
                if lines and abs(lines[-1][-1][1][1] - c[1][1]) < 2:
                    lines[-1].append(c)
                else:
                    lines.append([c])
            rects = [fitz.Rect(min(c[1][0] for c in ln), min(c[1][1] for c in ln), max(c[1][2] for c in ln), max(c[1][3] for c in ln)) for ln in lines]
            for r in rects:
                page.add_redact_annot(r, fill=(1, 1, 1))
            first = boxes[0]
            # text right after it on the same line: the value must fit in the placeholder's place
            tail = end < len(chars) and chars[end][0] != "\n" and len(lines) == 1
            room = rects[0].width + first[2] * 0.6 if tail else page.rect.width - rects[0].x0 - 36
            writes.append((rects[0], str(value), first[2], _font(first[3]), first[4], room))
        if writes:
            page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
            for rect, value, size, font, color, room in writes:
                rgb = ((color >> 16) & 255) / 255, ((color >> 8) & 255) / 255, (color & 255) / 255
                width = fitz.get_text_length(value, fontname=font, fontsize=size)
                fs = size if width <= room else max(size * room / width, size * 0.55)
                page.insert_text((rect.x0, rect.y1 - (rect.height - size) / 2 - size * 0.2), value, fontname=font, fontsize=fs, color=rgb)
    out = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return out


def pdf_fields(source: bytes) -> list[str]:
    import fitz
    doc = fitz.open(stream=source, filetype="pdf")
    found = set()
    for page in doc:
        found.update(f for _, _, f in _placeholders("".join(c[0] for c in _chars(page))))
    return sorted(found)
