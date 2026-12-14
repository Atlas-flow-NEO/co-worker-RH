"""Equipment inventory agent: who holds what, stock, alerts, hand-over and return."""
from app.agents.runtime import STAFF, ToolError, ctx, hr_tool, link, norm, one_person, run_handler, tr
from app.routers import assets as assets_router

A = "inventory"
STATUSES = ("available", "assigned", "repair", "retired", "lost")


def _row(a: dict) -> dict:
    emp = a.get("employees") or {}
    return {
        "id": a["id"], "code": a.get("asset_tag"), "name": a["name"], "category": a.get("category"),
        "brand_model": " ".join(x for x in [a.get("brand"), a.get("model")] if x) or None,
        "serial": a.get("serial_number"), "status": a.get("status"), "condition": a.get("condition"),
        "holder": emp.get("full_name"), "site": a.get("location"), "price_mad": a.get("purchase_price"),
        "warranty_end": a.get("warranty_end"),
    }


def _all() -> list[dict]:
    return run_handler(assets_router.list_assets, None, None, None, None, ctx().db, ctx().user).get("data") or []


def _find(ref: str) -> dict:
    """One item by id, inventory code, serial number or (unique) name."""
    q = norm(ref)
    if not q:
        raise ToolError(tr("Indiquez le matériel (code, n° de série ou nom).", "Say which item (code, serial or name).", "حدد المعدّة (الرمز أو الرقم التسلسلي أو الاسم)."))
    rows = _all()
    exact = [a for a in rows if q in (norm(a["id"]), norm(a.get("asset_tag")), norm(a.get("serial_number")))]
    if exact:
        return exact[0]
    hits = [a for a in rows if q in norm(f"{a['name']} {a.get('brand') or ''} {a.get('model') or ''}")]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise ToolError(tr(f"Aucun matériel ne correspond à « {ref} ».", f"No equipment matches \"{ref}\".", f"لا توجد معدّة تطابق «{ref}»."))
    names = ", ".join(f"{a.get('asset_tag')} {a['name']}" for a in hits[:6])
    raise ToolError(tr(f"Plusieurs matériels correspondent : {names}. Précisez le code.", f"Several items match: {names}. Give the code.", f"عدة معدات مطابقة: {names}. حدد الرمز."))


def _open(a: dict) -> dict:
    return link(f"/app/inventory?asset={a['id']}", tr("Ouvrir la fiche", "Open the item", "فتح البطاقة"))


@hr_tool(A, ("Liste du matériel", "Equipment list", "قائمة المعدات"))
def list_equipment(status: str = "", category: str = "", employee: str = "", search: str = "", limit: int = 40) -> dict:
    """Equipment in the inventory with its holder, status and value.

    Args:
      status: available (in stock), assigned, repair, retired or lost. Empty = all.
      category: laptop, screen, phone, tablet, accessory, printer, vehicle, furniture, badge or other. Empty = all.
      employee: Only what this person holds (name or id). Empty = everyone.
      search: Free text on name, code, serial, brand, model or site.
      limit: Maximum rows (default 40).
    """
    rows = _all()
    if status:
        if status not in STATUSES:
            raise ToolError(f"status: {', '.join(STATUSES)}")
        rows = [a for a in rows if a.get("status") == status]
    if category:
        rows = [a for a in rows if (a.get("category") or "other") == category]
    if employee:
        emp_id = one_person(employee, STAFF | {"intern"})["id"]
        rows = [a for a in rows if a.get("employee_id") == emp_id]
    if search:
        q = norm(search)
        rows = [a for a in rows if q in norm(" ".join(str(a.get(k) or "") for k in ("name", "asset_tag", "serial_number", "brand", "model", "location")))]
    return {"count": len(rows), "items": [_row(a) for a in rows[:limit]],
            "links": [link("/app/inventory", tr("Ouvrir l'inventaire", "Open the inventory", "فتح الجرد"))]}


@hr_tool(A, ("Synthèse de l'inventaire", "Inventory summary", "ملخص الجرد"))
def inventory_summary() -> dict:
    """Totals of the inventory: items by status and category, fleet value (MAD), warranties ending within 30 days and
    equipment still held by people who left the company."""
    s = run_handler(assets_router.asset_stats, ctx().db, ctx().user)
    return {**s, "links": [link("/app/inventory", tr("Ouvrir l'inventaire", "Open the inventory", "فتح الجرد"))]}


@hr_tool(A, ("Détail d'un matériel", "Equipment details", "تفاصيل معدّة"))
def equipment_details(item: str) -> dict:
    """One item with its full history (hand-overs, returns, repairs).

    Args:
      item: Inventory code (ATN-0001), serial number, id or name.
    """
    a = _find(item)
    full = run_handler(assets_router.get_asset, a["id"], ctx().db, ctx().user)
    hist = [{"date": e.get("created_at", "")[:10], "event": e.get("kind"), "employee": (e.get("employees") or {}).get("full_name"),
             "note": e.get("note"), "by": e.get("actor_name")} for e in full.get("events") or []]
    return {**_row(full), "supplier": full.get("supplier"), "purchase_date": full.get("purchase_date"), "notes": full.get("notes"),
            "history": hist[:20], "links": [_open(full)]}


def _assign_preview(a: dict) -> dict:
    item = _find(a.get("item", ""))
    r = one_person(a.get("employee", ""), STAFF | {"intern"})
    if item.get("status") in ("retired", "lost"):
        raise ToolError(tr("Ce matériel est sorti de l'inventaire.", "This item is out of the inventory.", "هذه المعدّة خارج الجرد."))
    holder = (item.get("employees") or {}).get("full_name")
    details = [[tr("Matériel", "Item", "المعدّة"), f"{item.get('asset_tag')} {item['name']}"], [tr("À", "To", "إلى"), r["full_name"]]]
    if holder:
        details.append([tr("Repris à", "Taken from", "يُسترجع من"), holder])
    details.append([tr("Fiche", "Form", "الوثيقة"), tr("Fiche de remise PDF ajoutée à ses documents", "PDF hand-over form added to their documents", "وثيقة تسليم PDF تضاف إلى ملفاته")])
    return {"summary": tr(f"Remettre {item['name']} à {r['full_name']}", f"Hand {item['name']} to {r['full_name']}", f"تسليم {item['name']} إلى {r['full_name']}"), "details": details}


@hr_tool(A, ("Attribuer du matériel", "Assign equipment", "تسليم معدّة"), write=True, preview=_assign_preview)
def assign_equipment(item: str, employee: str, note: str = "") -> dict:
    """Hand an item to an employee (or transfer it from its current holder). A PDF hand-over form is generated and filed
    in the employee's documents.

    Args:
      item: Inventory code, serial number, id or name of the item.
      employee: Name or id of the person receiving it.
      note: Remarks written on the form (e.g. "with charger").
    """
    a = _find(item)
    r = one_person(employee, STAFF | {"intern"})
    body = assets_router.AssignBody(employee_id=r["id"], note=note or None)
    out = run_handler(assets_router.assign_asset, a["id"], body, ctx().db, ctx().user)
    return {"done": True, "item": a["name"], "code": a.get("asset_tag"), "employee": r["full_name"], "form_filed": out.get("filed"), "links": [_open(a)]}


def _return_preview(a: dict) -> dict:
    item = _find(a.get("item", ""))
    holder = (item.get("employees") or {}).get("full_name")
    if not holder:
        raise ToolError(tr("Ce matériel n'est attribué à personne.", "This item is not assigned to anyone.", "هذه المعدّة غير مسلّمة لأحد."))
    rep = a.get("to_repair") in (True, "true", "True", 1)
    return {"summary": tr(f"Récupérer {item['name']} auprès de {holder}", f"Take {item['name']} back from {holder}", f"استرجاع {item['name']} من {holder}"),
            "details": [[tr("Après", "Then", "بعد ذلك"), tr("Envoyé en réparation", "Sent to repair", "يُرسل للإصلاح") if rep else tr("Remis en stock", "Back in stock", "يعود للمخزون")]]}


@hr_tool(A, ("Récupérer du matériel", "Take back equipment", "استرجاع معدّة"), write=True, preview=_return_preview)
def return_equipment(item: str, condition: str = "", note: str = "", to_repair: bool = False) -> dict:
    """Take an item back from the person who holds it (return form generated). It goes back to stock, or to repair.

    Args:
      item: Inventory code, serial number, id or name.
      condition: new, good, fair or damaged (default: unchanged).
      note: Remarks (e.g. "scratched screen").
      to_repair: true to send it to repair instead of back to stock.
    """
    a = _find(item)
    if condition and condition not in ("new", "good", "fair", "damaged"):
        raise ToolError("condition: new, good, fair, damaged")
    body = assets_router.ReturnBody(condition=condition or None, note=note or None, next_status="repair" if to_repair else "available")
    out = run_handler(assets_router.return_asset, a["id"], body, ctx().db, ctx().user)
    return {"done": True, "item": a["name"], "status": out.get("status"), "form_filed": out.get("filed"), "links": [_open(a)]}
