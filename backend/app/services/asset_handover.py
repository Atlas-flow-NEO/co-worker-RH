"""Fiche de remise / restitution de matériel (PDF, A4) with the company letterhead from Settings."""
import base64
import io
from datetime import datetime
from typing import Any, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

TEAL = colors.HexColor("#0e6f84")
INK = colors.HexColor("#14262c")
MUTED = colors.HexColor("#5d7079")
LINE = colors.HexColor("#d5e3e7")
SOFT = colors.HexColor("#e4f2f4")

CONDITIONS = {"new": "Neuf", "good": "Bon état", "fair": "État moyen", "damaged": "Endommagé"}


def _image(data_url: Optional[str]) -> Optional[ImageReader]:
    """Settings keep logo / signature / stamp as data URLs; SVG cannot be drawn here and is skipped."""
    if not data_url or not data_url.startswith("data:image/") or "svg" in data_url[:30]:
        return None
    try:
        return ImageReader(io.BytesIO(base64.b64decode(data_url.split(",", 1)[1])))
    except Exception:
        return None


def _fit(c: canvas.Canvas, img: ImageReader, x: float, y: float, max_w: float, max_h: float) -> None:
    w, h = img.getSize()
    k = min(max_w / w, max_h / h)
    c.drawImage(img, x, y, w * k, h * k, mask="auto")


def _date(v: Any) -> str:
    if not v:
        return "—"
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).strftime("%d/%m/%Y")
    except ValueError:
        return str(v)


def build(asset: dict, employee: dict, event: dict, company: dict, brand: dict) -> bytes:
    """`event.kind` is "assigned" (remise) or "returned" (restitution)."""
    returning = event.get("kind") == "returned"
    title = "FICHE DE RESTITUTION DE MATÉRIEL" if returning else "FICHE DE REMISE DE MATÉRIEL"
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    W, H = A4
    left, right = 20 * mm, W - 20 * mm

    # Letterhead
    top = H - 18 * mm
    logo = _image(brand.get("logo"))
    if logo:
        _fit(c, logo, left, top - 16 * mm, 40 * mm, 16 * mm)
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 13)
    c.drawRightString(right, top - 4 * mm, company.get("name") or "")
    c.setFont("Helvetica", 8.5)
    c.setFillColor(MUTED)
    lines = [
        " ".join(x for x in [company.get("address"), company.get("city")] if x),
        " · ".join(x for x in [company.get("phone"), company.get("email")] if x),
        " · ".join(f"{k.upper()} {company[k]}" for k in ("ice", "rc", "cnss") if company.get(k)),
    ]
    y = top - 9 * mm
    for ln in [x for x in lines if x]:
        c.drawRightString(right, y, ln)
        y -= 4 * mm
    c.setStrokeColor(TEAL)
    c.setLineWidth(1.4)
    c.line(left, top - 21 * mm, right, top - 21 * mm)

    # Title
    y = top - 34 * mm
    c.setFillColor(TEAL)
    c.setFont("Helvetica-Bold", 16)
    c.drawCentredString(W / 2, y, title)
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 9)
    ref = (asset.get("asset_tag") or str(asset.get("id", ""))[:8]).upper()
    c.drawCentredString(W / 2, y - 6 * mm, f"Réf. {ref}  ·  {_date(event.get('created_at'))}")

    def section(y0: float, heading: str, rows: list[tuple[str, str]]) -> float:
        c.setFillColor(SOFT)
        c.roundRect(left, y0 - 7 * mm, right - left, 7 * mm, 2 * mm, stroke=0, fill=1)
        c.setFillColor(TEAL)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(left + 4 * mm, y0 - 4.8 * mm, heading)
        yy = y0 - 13 * mm
        col = (right - left) / 2
        for i, (k, v) in enumerate(rows):
            x = left + 4 * mm + (i % 2) * col
            if i and i % 2 == 0:
                yy -= 10 * mm
            c.setFillColor(MUTED)
            c.setFont("Helvetica", 7.5)
            c.drawString(x, yy + 3.6 * mm, k.upper())
            c.setFillColor(INK)
            c.setFont("Helvetica-Bold", 10)
            c.drawString(x, yy - 0.6 * mm, (v or "—")[:52])
        return yy - 12 * mm

    y = section(y - 16 * mm, "Collaborateur", [
        ("Nom complet", employee.get("full_name")),
        ("Matricule", employee.get("matricule")),
        ("Poste", employee.get("position")),
        ("Département", employee.get("department")),
        ("CIN", employee.get("cin")),
        ("E-mail", employee.get("email")),
    ])
    y = section(y, "Matériel", [
        ("Désignation", asset.get("name")),
        ("Catégorie", asset.get("category")),
        ("Marque / modèle", " ".join(x for x in [asset.get("brand"), asset.get("model")] if x)),
        ("N° de série", asset.get("serial_number")),
        ("Code inventaire", asset.get("asset_tag")),
        ("État constaté", CONDITIONS.get(event.get("condition") or "", event.get("condition") or "")),
    ])

    if event.get("note"):
        c.setFillColor(MUTED)
        c.setFont("Helvetica", 7.5)
        c.drawString(left + 4 * mm, y + 3 * mm, "OBSERVATIONS")
        c.setFillColor(INK)
        c.setFont("Helvetica", 9.5)
        t = c.beginText(left + 4 * mm, y - 2 * mm)
        words, line = str(event["note"]).split(), ""
        for w in words:
            if c.stringWidth(line + " " + w, "Helvetica", 9.5) > right - left - 8 * mm:
                t.textLine(line)
                line = w
            else:
                line = (line + " " + w).strip()
        t.textLine(line)
        c.drawText(t)
        y -= 6 * mm + 5 * mm * (1 + len(words) // 14)

    # Commitment
    c.setFillColor(INK)
    c.setFont("Helvetica", 9.5)
    text = (
        [
            "Le collaborateur restitue le matériel ci-dessus à l'entreprise, dans l'état constaté. Les deux",
            "parties reconnaissent l'exactitude des informations portées sur la présente fiche.",
        ]
        if returning else
        [
            "Le collaborateur reconnaît avoir reçu le matériel ci-dessus, dans l'état constaté. Il s'engage à en",
            "prendre soin, à l'utiliser à des fins professionnelles et à le restituer à la fin de sa mission",
            "ou à la première demande de l'entreprise. Toute perte, vol ou dégradation doit être signalé sans délai.",
        ]
    )
    y -= 4 * mm
    for ln in text:
        c.drawString(left, y, ln)
        y -= 5 * mm

    # Signatures
    y -= 8 * mm
    box_w, box_h = (right - left - 10 * mm) / 2, 34 * mm
    for i, label in enumerate(["Le collaborateur", "Pour l'entreprise"]):
        x = left + i * (box_w + 10 * mm)
        c.setStrokeColor(LINE)
        c.setLineWidth(0.8)
        c.roundRect(x, y - box_h, box_w, box_h, 2 * mm, stroke=1, fill=0)
        c.setFillColor(MUTED)
        c.setFont("Helvetica", 8)
        c.drawString(x + 3 * mm, y - 5 * mm, label + " — lu et approuvé, signature")
        if i == 1:
            c.setFillColor(INK)
            c.setFont("Helvetica-Bold", 9)
            c.drawString(x + 3 * mm, y - 10 * mm, event.get("actor_name") or "")
            for j, key in enumerate(("signature", "stamp")):
                img = _image(brand.get(key))
                if img:
                    _fit(c, img, x + 4 * mm + j * (box_w / 2), y - box_h + 3 * mm, box_w / 2 - 8 * mm, 20 * mm)

    c.setFillColor(MUTED)
    c.setFont("Helvetica", 7)
    c.drawCentredString(W / 2, 12 * mm, f"Document généré par Atam — {company.get('name') or ''}")
    c.showPage()
    c.save()
    return buf.getvalue()
