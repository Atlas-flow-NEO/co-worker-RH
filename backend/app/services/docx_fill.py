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

from app.services.template_blanks import BLANK, BRACKET, ai_key, ask_ai, field_for, field_for_bracket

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


def _spans(full: str, unknown: dict | None = None) -> list[tuple[int, int, str]]:
    """(start, end, field) of every placeholder of a paragraph: {{field}}, « ____ », « [label] », « Label ⇥ »."""
    spans: list[tuple[int, int, str]] = [(m.start(), m.end(), m.group(1)) for m in FIELD.finditer(full)]
    taken = lambda i: any(s <= i < e for s, e, _ in spans)
    def other(m, label=None):
        # not named by the rules: the AI may know it from the person's data
        if unknown is None:
            return None
        k = ai_key(full[:m.start()], label)
        if k:
            unknown.setdefault(k, {"placeholder": m.group(0)[:90], "context": full[max(0, m.start() - 160):m.end() + 80]})
        return k
    for m in BLANK.finditer(full):
        if not taken(m.start()):
            f = field_for(full[:m.start()]) or other(m)
            if f:
                spans.append((m.start(), m.end(), f))
    for m in BRACKET.finditer(full):
        if not taken(m.start()):
            f = field_for_bracket(full[:m.start()], m.group(1)) or other(m, m.group(1))
            if f:
                spans.append((m.start(), m.end(), f))
    # a form line: « Nom et prénom <tab> » with nothing after the tab (Word draws the dotted leader)
    lab = re.match(r"^([^\t]{2,80}?)\s*\t\s*$", full)
    if lab and not spans:
        f = field_for(lab.group(1))
        if f:
            spans.append((len(full.rstrip(" \u00a0")), len(full), f))
    return spans


def fill_paragraph(p, ctx: dict, with_ai: bool = False) -> list[str]:
    """Fill the placeholders of one paragraph inside its runs. Returns the fields used."""
    used: list[str] = []
    full = "".join(r.text for r in p.runs)
    # from the end, so earlier offsets stay valid
    for start, end, field in sorted(_spans(full, {} if with_ai else None), reverse=True):
        value = ctx.get(field)
        if value in (None, ""):
            continue  # unknown value: the placeholder stays, to be filled by hand
        if start == end or start >= len(full):
            p.runs[-1].text = p.runs[-1].text + str(value)
        else:
            _replace_span(p.runs, start, end, str(value))
        used.append(field)
    return used


def _join_split_brackets(paras: list) -> None:
    """« [Numéro de » | « CIN], a effectué… »: a bracket cut over two lines (documents made from a PDF) is put
    back together in the first line, so it can be filled like any other."""
    for a, b in zip(paras, paras[1:]):
        ta = "".join(r.text for r in a.runs)
        if ta.rfind("[") <= ta.rfind("]"):
            continue
        tb = "".join(r.text for r in b.runs)
        close = tb.find("]")
        if close < 0 or 0 <= tb.find("[") < close or close > 60:
            continue
        end = close + 1
        while end < len(tb) and tb[end] in ",.;:":   # the punctuation that follows goes up with it
            end += 1
        piece = tb[:end]
        a.runs[-1].text = a.runs[-1].text.rstrip() + " " + piece.lstrip()
        _replace_span(b.runs, 0, end, "")
        if b.runs and b.runs[0].text.startswith(" "):
            b.runs[0].text = b.runs[0].text.lstrip()


def fill_docx(source: bytes, ctx: dict, use_ai: bool = True) -> bytes:
    from docx import Document
    doc = Document(io.BytesIO(source))
    paras = [p for p in _paragraphs(doc) if p.runs]
    _join_split_brackets(paras)
    if use_ai:
        unknown: dict = {}
        for p in paras:
            _spans("".join(r.text for r in p.runs), unknown)
        ctx = {**ctx, **ask_ai(unknown, ctx)}
    for p in paras:
        fill_paragraph(p, ctx, with_ai=use_ai)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def docx_fields(source: bytes) -> list[str]:
    """The fields a Word document asks for (to show them before generating)."""
    from docx import Document
    doc = Document(io.BytesIO(source))
    found: set[str] = set()
    paras = [p for p in _paragraphs(doc) if p.runs]
    _join_split_brackets(paras)
    for p in paras:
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


def _editable(doc) -> list:
    """Paragraphs a person can edit after generation: body and tables, in reading order (not header / footer)."""
    def walk(container):
        for p in container.paragraphs:
            yield p
        for t in getattr(container, "tables", []):
            seen = set()
            for row in t.rows:
                for cell in row.cells:
                    if id(cell._tc) in seen:   # merged cells come back several times
                        continue
                    seen.add(id(cell._tc))
                    yield from walk(cell)
    return [p for p in walk(doc) if p.runs]


def docx_paragraphs(data: bytes) -> list[str]:
    from docx import Document
    return ["".join(r.text for r in p.runs) for p in _editable(Document(io.BytesIO(data)))]


def _insert_at(runs, at: int, text: str) -> None:
    """Insert text at a position, in the run that ends there (so it takes the formatting of what precedes it)."""
    pos = 0
    for r in runs:
        if pos <= at <= pos + len(r.text):
            k = at - pos
            r.text = r.text[:k] + text + r.text[k:]
            return
        pos += len(r.text)
    if runs:
        runs[-1].text += text


def _apply_diff(runs, old: str, new: str) -> None:
    """Turn old into new word by word, from the end so positions stay valid."""
    import difflib
    tok = lambda s: re.findall(r"\s+|\w+|[^\w\s]", s)
    a, b = tok(old), tok(new)
    starts_a = [0]
    for t in a:
        starts_a.append(starts_a[-1] + len(t))
    ops = difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes()
    for op, i1, i2, j1, j2 in reversed(ops):
        if op == "equal":
            continue
        text = "".join(b[j1:j2])
        if op == "insert":
            _insert_at(runs, starts_a[i1], text)
        else:  # replace / delete
            _replace_span(runs, starts_a[i1], starts_a[i2], text)


def edit_docx(data: bytes, changes: dict[int, str]) -> bytes:
    """Replace the text of some paragraphs. Only the part that changed is rewritten, inside the runs that
    held it, so the bold words, fonts and spacing around it stay as they were."""
    from docx import Document
    doc = Document(io.BytesIO(data))
    paras = _editable(doc)
    for i, new in changes.items():
        if not 0 <= i < len(paras):
            continue
        p = paras[i]
        old = "".join(r.text for r in p.runs)
        if new == old:
            continue
        _apply_diff(p.runs, old, new)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
