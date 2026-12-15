"""Fill the company's own Word document, without touching its layout.

The original .docx is kept as uploaded. At generation time only the text of the blanks
(« ______ ») and of {{fields}} changes, inside the runs that already hold them, so fonts,
spacing, tables, header, logo, footer and page setup stay exactly as the company wrote them.
LibreOffice then turns the filled file into a PDF that looks like Word's.
"""
import io
import os
import re
import shutil
import subprocess
import tempfile
from typing import Iterable

from app.services.template_blanks import BLANK, BRACKET, field_for, field_for_bracket

FIELD = re.compile(r"\{\{\s*(\w+)\s*\}\}")


def _paragraphs(doc) -> Iterable:
    """Every paragraph of the document: body, tables (nested too), headers and footers."""
    def walk(container):
        for p in container.paragraphs:
            yield p
        for t in getattr(container, "tables", []):
            for row in t.rows:
                for cell in row.cells:
                    yield from walk(cell)
    yield from walk(doc)
    for s in doc.sections:
        for part in (s.header, s.first_page_header, s.even_page_header, s.footer, s.first_page_footer, s.even_page_footer):
            try:
                if not part.is_linked_to_previous:
                    yield from walk(part)
            except Exception:
                continue


def _replace_span(runs, start: int, end: int, value: str) -> None:
    """Put `value` in place of characters [start, end) of the paragraph, keeping each run's format."""
    pos = 0
    first = True
    for r in runs:
        text = r.text
        r_start, r_end = pos, pos + len(text)
        pos = r_end
        if r_end <= start or r_start >= end:
            continue
        a, b = max(start, r_start) - r_start, min(end, r_end) - r_start
        if first:
            r.text = text[:a] + value + text[b:]
            first = False
        else:
            r.text = text[:a] + text[b:]


def _spans(full: str) -> list[tuple[int, int, str]]:
    """(start, end, field) of every placeholder of a paragraph: {{field}}, « ____ », « [label] », « Label ⇥ »."""
    spans: list[tuple[int, int, str]] = [(m.start(), m.end(), m.group(1)) for m in FIELD.finditer(full)]
    taken = lambda i: any(s <= i < e for s, e, _ in spans)
    for m in BLANK.finditer(full):
        if not taken(m.start()):
            f = field_for(full[:m.start()])
            if f:
                spans.append((m.start(), m.end(), f))
    for m in BRACKET.finditer(full):
        if not taken(m.start()):
            f = field_for_bracket(full[:m.start()], m.group(1))
            if f:
                spans.append((m.start(), m.end(), f))
    # a form line: « Nom et prénom <tab> » with nothing after the tab (Word draws the dotted leader)
    lab = re.match(r"^([^\t]{2,80}?)\s*\t\s*$", full)
    if lab and not spans:
        f = field_for(lab.group(1))
        if f:
            spans.append((len(full.rstrip(" \u00a0")), len(full), f))
    return spans


def fill_paragraph(p, ctx: dict) -> list[str]:
    """Fill the placeholders of one paragraph inside its runs. Returns the fields used."""
    used: list[str] = []
    full = "".join(r.text for r in p.runs)
    # from the end, so earlier offsets stay valid
    for start, end, field in sorted(_spans(full), reverse=True):
        value = ctx.get(field)
        if value in (None, ""):
            continue  # unknown value: the placeholder stays, to be filled by hand
        if start == end or start >= len(full):
            p.runs[-1].text = p.runs[-1].text + str(value)
        else:
            _replace_span(p.runs, start, end, str(value))
        used.append(field)
    return used


def fill_docx(source: bytes, ctx: dict) -> bytes:
    from docx import Document
    doc = Document(io.BytesIO(source))
    for p in _paragraphs(doc):
        if p.runs:
            fill_paragraph(p, ctx)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def docx_fields(source: bytes) -> list[str]:
    """The fields a Word document asks for (to show them before generating)."""
    from docx import Document
    doc = Document(io.BytesIO(source))
    found: set[str] = set()
    for p in _paragraphs(doc):
        found.update(f for _, _, f in _spans("".join(r.text for r in p.runs)))
    return sorted(found)


def soffice() -> str | None:
    return shutil.which("soffice") or shutil.which("libreoffice")


def docx_to_pdf(data: bytes, timeout: int = 90) -> bytes | None:
    """Word → PDF with LibreOffice (same layout as Word). None if LibreOffice is not installed."""
    exe = soffice()
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "document.docx")
        with open(src, "wb") as f:
            f.write(data)
        subprocess.run(
            [exe, f"-env:UserInstallation=file://{tmp}/profile", "--headless", "--convert-to", "pdf", "--outdir", tmp, src],
            check=True, timeout=timeout, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        out = os.path.join(tmp, "document.pdf")
        if not os.path.exists(out):
            return None
        with open(out, "rb") as f:
            return f.read()


def pdf_to_docx(data: bytes) -> bytes | None:
    """PDF → Word (pdf2docx), so a PDF model can be filled with text that reflows. None if unavailable."""
    try:
        from pdf2docx import Converter
    except ImportError:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = os.path.join(tmp, "in.pdf"), os.path.join(tmp, "out.docx")
        with open(src, "wb") as f:
            f.write(data)
        cv = Converter(src)
        try:
            cv.convert(dst)
        finally:
            cv.close()
        with open(dst, "rb") as f:
            return f.read()
