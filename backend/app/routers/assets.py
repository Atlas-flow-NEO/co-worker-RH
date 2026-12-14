"""Inventaire du matériel: equipment register, hand-over / return with a signed PDF form, history, stats, CSV."""
import asyncio
import csv
import io
import os
import re
import unicodedata
import uuid
from datetime import date, datetime, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from supabase import Client

from app.config import settings
from app.database import get_db
from app.dependencies import require_hr_or_admin
from app.repositories import asset_repository as repo
from app.services import app_settings, asset_handover
from app.services import storage as file_storage
from app.services.audit import log_action

router = APIRouter(prefix="/assets", tags=["Assets Management"])

Status = Literal["available", "assigned", "repair", "retired", "lost"]
Condition = Literal["new", "good", "fair", "damaged"]
TAG_PREFIX = "ATN-"

EDITABLE = (
    "name", "category", "serial_number", "asset_tag", "brand", "model", "location", "condition",
    "purchase_date", "purchase_price", "supplier", "warranty_end", "photo_url", "notes",
)


class AssetFields(BaseModel):
    name: Optional[str] = Field(None, max_length=160)
    category: Optional[str] = Field(None, max_length=60)
    serial_number: Optional[str] = Field(None, max_length=120)
    asset_tag: Optional[str] = Field(None, max_length=40)
    brand: Optional[str] = Field(None, max_length=80)
    model: Optional[str] = Field(None, max_length=120)
    location: Optional[str] = Field(None, max_length=80)
    condition: Optional[Condition] = None
    purchase_date: Optional[date] = None
    purchase_price: Optional[float] = Field(None, ge=0)
    supplier: Optional[str] = Field(None, max_length=120)
    warranty_end: Optional[date] = None
    photo_url: Optional[str] = Field(None, max_length=400_000)
    notes: Optional[str] = Field(None, max_length=2000)


class AssetCreate(AssetFields):
    name: str = Field(..., min_length=1, max_length=160)
    employee_id: Optional[str] = None


class AssignBody(BaseModel):
    employee_id: str
    condition: Optional[Condition] = None
    note: Optional[str] = Field(None, max_length=1000)
    file_to_employee: bool = True


class ReturnBody(BaseModel):
    condition: Optional[Condition] = None
    note: Optional[str] = Field(None, max_length=1000)
    next_status: Literal["available", "repair"] = "available"
    file_to_employee: bool = True


class StatusBody(BaseModel):
    status: Literal["available", "repair", "retired", "lost"]
    note: Optional[str] = Field(None, max_length=1000)


# ── helpers ───────────────────────────────────────────────────────────────────

def _clean(payload: dict) -> dict:
    out = {}
    for k, v in payload.items():
        if isinstance(v, str):
            v = v.strip() or None
        if isinstance(v, date):
            v = v.isoformat()
        out[k] = v
    return out


def _next_tag(db: Client) -> str:
    n = 0
    for r in repo.asset_tags(db).data or []:
        m = re.fullmatch(re.escape(TAG_PREFIX) + r"(\d+)", r.get("asset_tag") or "")
        if m:
            n = max(n, int(m.group(1)))
    return f"{TAG_PREFIX}{n + 1:04d}"


def _get(db: Client, asset_id: str) -> dict:
    rows = repo.get_asset(db, asset_id).data
    if not rows:
        raise HTTPException(status_code=404, detail="Matériel introuvable")
    return rows[0]


def _employee(db: Client, employee_id: str) -> dict:
    rows = repo.get_employee(db, employee_id).data
    if not rows:
        raise HTTPException(status_code=404, detail="Employé introuvable")
    return rows[0]


def _event(db: Client, user: dict, asset_id: str, kind: str, **extra) -> dict:
    rec = {"asset_id": asset_id, "kind": kind, "actor_id": user["id"], "actor_name": user.get("full_name") or user.get("email")}
    rec.update({k: v for k, v in extra.items() if v is not None})
    try:
        return (repo.add_event(db, rec).data or [rec])[0]
    except Exception as e:  # history must never block the action itself
        print(f"[assets] event {kind} not saved: {e}")
        return rec


def _db_error(e: Exception) -> HTTPException:
    msg = str(e)
    if "duplicate key" in msg or "23505" in msg:
        field = "code inventaire" if "asset_tag" in msg else "numéro de série"
        return HTTPException(status_code=409, detail=f"Ce {field} existe déjà dans l'inventaire.")
    return HTTPException(status_code=400, detail=f"Erreur base de données : {msg}")


def _pdf(db: Client, asset: dict, employee: dict, event: dict) -> bytes:
    sections, _ = app_settings.load(db)
    return asset_handover.build(asset, employee, event, sections.get("company", {}), sections.get("assets", {}))


def _file_pdf(db: Client, user: dict, asset: dict, employee: dict, event: dict) -> Optional[str]:
    """Saves the hand-over form in the employee's documents (same storage as uploaded files)."""
    try:
        data = _pdf(db, asset, employee, event)
        rel = f"employees/{employee['id']}/{uuid.uuid4().hex}.pdf"
        full = os.path.join(settings.UPLOAD_DIR, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)
        kind = "Restitution" if event.get("kind") == "returned" else "Remise"
        label = asset.get("asset_tag") or asset.get("name")
        rec = {
            "employee_id": employee["id"], "name": f"{kind} matériel — {label}.pdf"[:150], "file_type": "autre",
            "file_path": rel, "file_size": len(data), "mime_type": "application/pdf", "uploaded_by": user["id"],
        }
        res = db.table("employee_files").insert(rec).execute()
        file_storage.durable_put(rel, data, "application/pdf")
        return (res.data or [{}])[0].get("id")
    except Exception as e:
        print(f"[assets] hand-over form not filed: {e}")
        return None


# ── list / stats / export (static paths before /{asset_id}) ──────────────────

@router.get("")
async def list_assets(
    employee_id: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    location: Optional[str] = None,
    db: Client = Depends(get_db),
    current_user: dict = Depends(require_hr_or_admin),
):
    rows = repo.list_assets(db, employee_id, category, status, location).data or []
    return {"data": rows, "count": len(rows)}


@router.get("/next-tag")
async def next_tag(db: Client = Depends(get_db), current_user: dict = Depends(require_hr_or_admin)):
    """The next free inventory code (ATN-0001, ATN-0002…)."""
    return {"asset_tag": _next_tag(db)}


@router.get("/stats")
async def asset_stats(db: Client = Depends(get_db), current_user: dict = Depends(require_hr_or_admin)):
    rows = repo.list_assets(db).data or []
    today = date.today()
    soon = today + timedelta(days=30)
    by_status: dict[str, int] = {}
    by_category: dict[str, dict] = {}
    warranty, departed = [], []
    value = 0.0
    for a in rows:
        st = a.get("status") or "available"
        by_status[st] = by_status.get(st, 0) + 1
        cat = a.get("category") or "autre"
        c = by_category.setdefault(cat, {"count": 0, "value": 0.0})
        c["count"] += 1
        price = float(a.get("purchase_price") or 0)
        if st not in ("retired", "lost"):
            value += price
            c["value"] += price
        w = a.get("warranty_end")
        if w and st not in ("retired", "lost") and today <= date.fromisoformat(w[:10]) <= soon:
            warranty.append({"id": a["id"], "name": a["name"], "asset_tag": a.get("asset_tag"), "warranty_end": w})
        emp = a.get("employees") or {}
        if st == "assigned" and emp and emp.get("status") not in (None, "active"):
            departed.append({"id": a["id"], "name": a["name"], "asset_tag": a.get("asset_tag"), "employee": emp.get("full_name")})
    return {
        "total": len(rows),
        "value": round(value, 2),
        "by_status": by_status,
        "by_category": by_category,
        "warranty_soon": sorted(warranty, key=lambda x: x["warranty_end"]),
        "departed_holders": departed,
    }


EXPORT_COLS = [
    ("asset_tag", "Code"), ("name", "Désignation"), ("category", "Catégorie"), ("brand", "Marque"), ("model", "Modèle"),
    ("serial_number", "N° de série"), ("status", "Statut"), ("condition", "État"), ("location", "Site"),
    ("holder", "Attribué à"), ("assigned_at", "Attribué le"), ("purchase_date", "Date d'achat"),
    ("purchase_price", "Prix (MAD)"), ("supplier", "Fournisseur"), ("warranty_end", "Fin de garantie"), ("notes", "Notes"),
]


@router.get("/export.csv")
async def export_assets(db: Client = Depends(get_db), current_user: dict = Depends(require_hr_or_admin)):
    rows = repo.list_assets(db).data or []
    buf = io.StringIO()
    buf.write("﻿")  # Excel opens UTF-8 correctly
    w = csv.writer(buf, delimiter=";")
    w.writerow([label for _, label in EXPORT_COLS])
    for a in rows:
        a = {**a, "holder": (a.get("employees") or {}).get("full_name")}
        w.writerow(["" if a.get(k) is None else a.get(k) for k, _ in EXPORT_COLS])
    return Response(
        buf.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="inventaire-{date.today().isoformat()}.csv"'},
    )


def _key(v) -> str:
    """Header / label key: no accents, lower case, words only ("N° de Série " -> "n de serie")."""
    t = unicodedata.normalize("NFKD", str(v or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


IMPORT_ALIASES = {
    "name": ("designation", "designation du materiel", "libelle", "intitule", "nom", "nom du materiel", "name", "article",
             "materiel", "equipement", "produit", "description", "item", "objet", "bien"),
    "category": ("categorie", "category", "type", "famille", "type de materiel", "nature"),
    "brand": ("marque", "brand", "fabricant", "constructeur"),
    "model": ("modele", "model", "reference", "ref"),
    "serial_number": ("n de serie", "numero de serie", "no de serie", "num serie", "serie", "serial", "serial number", "sn", "s n", "imei"),
    "asset_tag": ("code", "code inventaire", "n inventaire", "numero inventaire", "asset tag", "tag", "etiquette"),
    "location": ("site", "lieu", "location", "emplacement", "bureau", "localisation", "agence", "ville"),
    "purchase_date": ("date d achat", "date achat", "purchase date", "achat", "date d acquisition", "acquisition"),
    "purchase_price": ("prix mad", "prix", "price", "purchase price", "valeur", "montant", "cout", "prix d achat", "prix achat", "prix ttc", "prix ht"),
    "supplier": ("fournisseur", "supplier", "vendeur"),
    "warranty_end": ("fin de garantie", "garantie", "warranty end", "date fin garantie", "fin garantie"),
    "notes": ("notes", "note", "remarques", "remarque", "commentaire", "commentaires", "observations", "observation"),
    "holder": ("attribue a", "affecte a", "utilisateur", "detenteur", "employe", "collaborateur", "beneficiaire", "responsable"),
    "status": ("statut", "status", "etat du materiel"),
    "condition": ("etat", "condition"),
}
CATEGORY_WORDS = [
    ("laptop", ("ordinateur", "laptop", "pc", "portable", "macbook", "notebook", "thinkpad", "unite centrale", "desktop", "computer", "حاسوب")),
    ("screen", ("ecran", "moniteur", "screen", "monitor", "شاشة")),
    ("phone", ("telephone", "phone", "smartphone", "iphone", "mobile", "gsm", "هاتف")),
    ("tablet", ("tablette", "tablet", "ipad")),
    ("printer", ("imprimante", "printer", "scanner", "photocopieur", "copieur")),
    ("vehicle", ("vehicule", "voiture", "auto", "camion", "moto", "vehicle", "car")),
    ("furniture", ("mobilier", "bureau", "chaise", "fauteuil", "armoire", "table", "furniture")),
    ("badge", ("badge", "cle", "carte d acces", "key")),
    ("accessory", ("accessoire", "casque", "souris", "clavier", "chargeur", "cable", "accessory", "headset", "mouse", "keyboard", "dock")),
]
STATUS_WORDS = {"available": ("available", "en stock", "stock", "disponible"), "assigned": ("assigned", "attribue", "affecte"),
                "repair": ("repair", "en reparation", "reparation", "panne"), "retired": ("retired", "mis au rebut", "rebut", "reforme"),
                "lost": ("lost", "perdu", "vole", "perdu vole")}
CONDITION_WORDS = {"new": ("new", "neuf"), "good": ("good", "bon", "bon etat", "tres bon"), "fair": ("fair", "moyen", "usage", "use"),
                   "damaged": ("damaged", "endommage", "abime", "casse", "mauvais")}
HEADER_SCAN_ROWS = 15


def _category(v) -> str:
    k = _key(v)
    if k in {c for c, _ in CATEGORY_WORDS} or k == "other":
        return k
    for cat, words in CATEGORY_WORDS:
        if any(w == k or f" {w} " in f" {k} " for w in words):
            return cat
    return "other"


def _pick(table: dict, v) -> Optional[str]:
    k = _key(v)
    return next((code for code, words in table.items() if k in words), None)


def _price(v) -> Optional[float]:
    if isinstance(v, (int, float)):
        return float(v)
    t = re.sub(r"[^\d,.\-]", "", str(v))
    if not t:
        return None
    if "," in t and "." in t:  # 12.500,00 or 12,500.00: the last separator is the decimal one
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    else:
        t = t.replace(",", ".")
        if t.count(".") > 1:
            t = t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


def _text(v) -> str:
    if isinstance(v, float) and v.is_integer():
        return str(int(v))  # Excel turns 12345 into 12345.0
    return str(v).strip()


def _read_grids(raw: bytes, filename: str) -> list:
    """Every sheet of the file as a header-less grid (the header row is found afterwards)."""
    import pandas as pd

    if filename.endswith((".xlsx", ".xlsm", ".xls")):
        sheets = pd.read_excel(io.BytesIO(raw), sheet_name=None, header=None, dtype=object)
        return [df for df in sheets.values() if not df.empty]
    for enc in ("utf-8-sig", "cp1252"):  # Excel (FR) saves CSV files in Windows-1252
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("latin-1")
    first = text.splitlines()[0] if text else ""
    sep = max((";", ",", "\t"), key=first.count) if first else ";"
    return [pd.read_csv(io.StringIO(text), sep=sep, header=None, dtype=object, skip_blank_lines=True, engine="python")]


def _find_header(grid) -> Optional[tuple[int, dict]]:
    """Row index of the header and {field: column} — the first row (of the first 15) that names the item column."""
    for r in range(min(HEADER_SCAN_ROWS, len(grid))):
        cells = {c: _key(grid.iat[r, c]) for c in range(grid.shape[1])}
        mapping: dict = {}
        for field, aliases in IMPORT_ALIASES.items():
            col = next((c for c, k in cells.items() if k in aliases), None)
            if col is None and field == "name":  # "Désignation du matériel", "Nom de l'article"…
                col = next((c for c, k in cells.items() if k and any(k.startswith(a + " ") for a in ("designation", "libelle", "nom", "article", "materiel"))), None)
            if col is not None and col not in mapping.values():
                mapping[field] = col
        if "name" in mapping:
            return r, mapping
    return None


@router.post("/import")
async def import_assets(
    file: UploadFile = File(...),
    db: Client = Depends(get_db),
    current_user: dict = Depends(require_hr_or_admin),
):
    import pandas as pd

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Le fichier est vide.")
    try:
        grids = _read_grids(raw, (file.filename or "").lower())
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Fichier illisible (CSV ou Excel attendu) : {e}")

    found = None
    for grid in grids:
        hit = _find_header(grid)
        if hit:
            found = (grid, *hit)
            break
    if not found:
        seen = [str(v).strip() for g in grids[:1] for v in g.iloc[0].tolist() if pd.notna(v) and str(v).strip()][:8] if grids else []
        raise HTTPException(status_code=400, detail=(
            "Colonne du nom du matériel introuvable. Nommez-la « Désignation » (ou Libellé, Article, Matériel, Nom)."
            + (f" Colonnes lues : {', '.join(seen)}." if seen else "")
        ))
    grid, header_row, mapping = found

    people = {}
    if "holder" in mapping:
        for e in db.table("employees").select("id, full_name, email, status").execute().data or []:
            for k in (_key(e.get("full_name")), _key(e.get("email"))):
                if k:
                    people[k] = e

    created, errors, unknown_people = 0, [], set()
    for r in range(header_row + 1, len(grid)):
        rec, holder = {}, None
        for f, col in mapping.items():
            v = grid.iat[r, col]
            if v is None or (not isinstance(v, str) and pd.isna(v)) or (isinstance(v, str) and not v.strip()):
                continue
            if f in ("purchase_date", "warranty_end"):
                try:
                    v = pd.to_datetime(v, dayfirst=not isinstance(v, (datetime, date)) and not re.match(r"^\d{4}-", str(v))).date().isoformat()
                except Exception:
                    continue
            elif f == "purchase_price":
                v = _price(v)
                if v is None:
                    continue
            elif f == "category":
                v = _category(v)
            elif f == "status":
                v = _pick(STATUS_WORDS, v)
                if not v:
                    continue
            elif f == "condition":
                v = _pick(CONDITION_WORDS, v)
                if not v:
                    continue
            elif f == "holder":
                holder = people.get(_key(v))
                if not holder:
                    unknown_people.add(_text(v))
                continue
            else:
                v = _text(v)[:2000]
            rec[f] = v
        if not rec.get("name"):
            continue
        status = rec.pop("status", None)
        rec.setdefault("asset_tag", _next_tag(db))
        rec.setdefault("category", "other")
        rec["status"] = status if status in ("repair", "retired", "lost") else "available"
        try:
            asset = repo.create_asset(db, rec).data[0]
            _event(db, current_user, asset["id"], "created", note="Import")
            created += 1
        except Exception as e:
            errors.append({"line": r + 1, "error": _db_error(e).detail})
            continue
        if holder and rec["status"] == "available":
            try:  # no PDF for a bulk import: the forms would flood the employees' documents
                await assign_asset(asset["id"], AssignBody(employee_id=holder["id"], file_to_employee=False, note="Import"), db, current_user)
            except HTTPException as e:
                errors.append({"line": r + 1, "error": f"Créé mais non attribué : {e.detail}"})
    log_action(db, current_user["id"], "IMPORT", "asset", None)
    return {"created": created, "errors": errors[:50], "unknown_people": sorted(unknown_people)[:20]}


# ── single item ───────────────────────────────────────────────────────────────

@router.post("", status_code=201)
async def create_asset(body: AssetCreate, db: Client = Depends(get_db), current_user: dict = Depends(require_hr_or_admin)):
    payload = _clean(body.model_dump(exclude={"employee_id"}))
    payload = {k: v for k, v in payload.items() if v is not None}
    if not payload.get("name"):
        raise HTTPException(status_code=400, detail="La désignation est obligatoire.")
    payload.setdefault("asset_tag", _next_tag(db))
    payload.setdefault("condition", "good")
    payload["status"] = "available"
    try:
        asset = repo.create_asset(db, payload).data[0]
    except Exception as e:
        raise _db_error(e)
    _event(db, current_user, asset["id"], "created", condition=payload.get("condition"))
    log_action(db, current_user["id"], "CREATE", "asset", asset["id"])
    if body.employee_id:
        return await assign_asset(asset["id"], AssignBody(employee_id=body.employee_id), db, current_user)
    return _get(db, asset["id"])


@router.get("/{asset_id}")
async def get_asset(asset_id: str, db: Client = Depends(get_db), current_user: dict = Depends(require_hr_or_admin)):
    asset = _get(db, asset_id)
    try:
        events = repo.list_events(db, asset_id).data or []
    except Exception:
        events = []
    return {**asset, "events": events}


@router.patch("/{asset_id}")
async def update_asset(
    asset_id: str, body: AssetFields, db: Client = Depends(get_db), current_user: dict = Depends(require_hr_or_admin)
):
    before = _get(db, asset_id)
    payload = _clean({k: v for k, v in body.model_dump(exclude_unset=True).items() if k in EDITABLE})
    if "name" in payload and not payload["name"]:
        raise HTTPException(status_code=400, detail="La désignation est obligatoire.")
    if "asset_tag" in payload and not payload["asset_tag"]:
        payload["asset_tag"] = before.get("asset_tag") or _next_tag(db)  # the code is never left empty
    if not payload:
        return before
    try:
        repo.update_asset(db, asset_id, payload)
    except Exception as e:
        raise _db_error(e)
    changed = [k for k, v in payload.items() if str(before.get(k) or "") != str(v or "")]
    if changed:
        _event(db, current_user, asset_id, "updated", note=", ".join(changed))
    log_action(db, current_user["id"], "UPDATE", "asset", asset_id)
    return _get(db, asset_id)


@router.post("/{asset_id}/assign")
async def assign_asset(
    asset_id: str, body: AssignBody, db: Client = Depends(get_db), current_user: dict = Depends(require_hr_or_admin)
):
    asset = _get(db, asset_id)
    if asset.get("status") in ("retired", "lost"):
        raise HTTPException(status_code=409, detail="Ce matériel est sorti de l'inventaire.")
    if asset.get("status") == "assigned" and asset.get("employee_id") == body.employee_id:
        raise HTTPException(status_code=409, detail="Ce matériel est déjà attribué à cette personne.")
    emp = _employee(db, body.employee_id)
    prev = asset.get("employees") or {}
    if asset.get("employee_id") and asset.get("employee_id") != body.employee_id:
        _event(db, current_user, asset_id, "returned", employee_id=asset["employee_id"], condition=asset.get("condition"),
               note=f"Transféré à {emp['full_name']}")
    cond = body.condition or asset.get("condition") or "good"
    repo.update_asset(db, asset_id, {
        "employee_id": emp["id"], "status": "assigned", "assigned_at": datetime.now().isoformat(), "condition": cond,
    })
    ev = _event(db, current_user, asset_id, "assigned", employee_id=emp["id"], condition=cond, note=body.note)
    log_action(db, current_user["id"], "ASSIGN", "asset", asset_id)
    fresh = _get(db, asset_id)
    file_id = await asyncio.to_thread(_file_pdf, db, current_user, fresh, emp, ev) if body.file_to_employee else None
    return {**fresh, "event_id": ev.get("id"), "filed": bool(file_id), "previous_holder": prev.get("full_name")}


@router.post("/{asset_id}/return")
async def return_asset(
    asset_id: str, body: ReturnBody, db: Client = Depends(get_db), current_user: dict = Depends(require_hr_or_admin)
):
    asset = _get(db, asset_id)
    if not asset.get("employee_id"):
        raise HTTPException(status_code=409, detail="Ce matériel n'est attribué à personne.")
    emp = _employee(db, asset["employee_id"])
    cond = body.condition or asset.get("condition") or "good"
    next_status = "repair" if cond == "damaged" and body.next_status == "available" else body.next_status
    repo.update_asset(db, asset_id, {"employee_id": None, "status": next_status, "assigned_at": None, "condition": cond})
    ev = _event(db, current_user, asset_id, "returned", employee_id=emp["id"], condition=cond, note=body.note)
    if next_status == "repair":
        _event(db, current_user, asset_id, "repair", condition=cond)
    log_action(db, current_user["id"], "RETURN", "asset", asset_id)
    fresh = _get(db, asset_id)
    file_id = await asyncio.to_thread(_file_pdf, db, current_user, {**fresh, "employees": emp}, emp, ev) if body.file_to_employee else None
    return {**fresh, "event_id": ev.get("id"), "filed": bool(file_id)}


@router.post("/{asset_id}/status")
async def set_status(
    asset_id: str, body: StatusBody, db: Client = Depends(get_db), current_user: dict = Depends(require_hr_or_admin)
):
    asset = _get(db, asset_id)
    if asset.get("employee_id"):
        raise HTTPException(status_code=409, detail="Récupérez d'abord le matériel auprès de la personne qui l'a.")
    kind = {"available": "repaired" if asset.get("status") == "repair" else "available", "repair": "repair",
            "retired": "retired", "lost": "lost"}[body.status]
    repo.update_asset(db, asset_id, {"status": body.status})
    _event(db, current_user, asset_id, kind, note=body.note)
    log_action(db, current_user["id"], "STATUS", "asset", asset_id)
    return _get(db, asset_id)


@router.get("/{asset_id}/handover.pdf")
async def handover_pdf(
    asset_id: str, event_id: Optional[str] = None, db: Client = Depends(get_db), current_user: dict = Depends(require_hr_or_admin)
):
    asset = _get(db, asset_id)
    if event_id:
        rows = repo.get_event(db, event_id).data or []
        if not rows or rows[0]["asset_id"] != asset_id or rows[0]["kind"] not in ("assigned", "returned"):
            raise HTTPException(status_code=404, detail="Remise introuvable")
        ev = rows[0]
    elif asset.get("employee_id"):
        events = [e for e in (repo.list_events(db, asset_id).data or []) if e["kind"] == "assigned"]
        ev = events[0] if events else {"kind": "assigned", "created_at": asset.get("assigned_at"), "condition": asset.get("condition")}
    else:
        raise HTTPException(status_code=409, detail="Ce matériel n'est attribué à personne.")
    emp_id = ev.get("employee_id") or asset.get("employee_id")
    if not emp_id:
        raise HTTPException(status_code=409, detail="Aucun collaborateur lié à cette remise.")
    data = await asyncio.to_thread(_pdf, db, asset, _employee(db, emp_id), ev)
    tag = re.sub(r"[^A-Za-z0-9-]", "", asset.get("asset_tag") or "materiel")
    return StreamingResponse(io.BytesIO(data), media_type="application/pdf",
                             headers={"Content-Disposition": f'inline; filename="fiche-{tag}.pdf"'})


@router.delete("/{asset_id}", status_code=204)
async def delete_asset(asset_id: str, db: Client = Depends(get_db), current_user: dict = Depends(require_hr_or_admin)):
    asset = _get(db, asset_id)
    if asset.get("employee_id"):
        raise HTTPException(status_code=409, detail="Récupérez d'abord le matériel avant de le supprimer.")
    repo.delete_asset(db, asset_id)
    log_action(db, current_user["id"], "DELETE", "asset", asset_id)
