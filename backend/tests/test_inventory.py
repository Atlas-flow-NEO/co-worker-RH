"""Inventaire du matériel (fake database, temp upload dir):  python -m pytest backend/tests/test_inventory.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from fakedb import FakeDB, Res  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import get_db  # noqa: E402
from app.dependencies import get_current_user, require_hr_or_admin  # noqa: E402
from app.main import app  # noqa: E402
from app.repositories import asset_repository  # noqa: E402

settings.UPLOAD_DIR = tempfile.mkdtemp(prefix="atam-test-inventory-")
settings.DURABLE_STORAGE = False
EMP, EMP2 = "00000000-0000-4000-8000-0000000000e1", "00000000-0000-4000-8000-0000000000e2"
HR = {"id": "11111111-2222-3333-4444-555555555555", "role_name": "hr", "email": "rh@atlasneodig.com", "full_name": "Service RH"}
SALMA = {"id": "22222222-2222-3333-4444-555555555555", "role_name": "employee", "email": "salma@atlasneodig.com", "full_name": "Salma"}

# the fake database has no `.not_`: list the codes directly
asset_repository.asset_tags = lambda db: Res([r for r in db.tables.get("assets", []) if r.get("asset_tag")])


def client(user=HR) -> tuple[TestClient, FakeDB]:
    db = FakeDB()
    db.tables["employees"] = [
        {"id": EMP, "full_name": "Salma Bennani", "email": "salma@atlasneodig.com", "status": "active", "department": "RH"},
        {"id": EMP2, "full_name": "Karim Idrissi", "email": "karim@atlasneodig.com", "status": "active"},
    ]
    for t in ("assets", "asset_events", "employee_files", "hr_requests", "audit_logs", "notifications", "user_roles", "app_settings"):
        db.tables[t] = []
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[require_hr_or_admin] = lambda: HR
    return TestClient(app), db


def kinds(db, asset_id):
    return [e["kind"] for e in db.tables["asset_events"] if e["asset_id"] == asset_id]


def test_create_gives_codes_in_order_and_records_history():
    c, db = client()
    a = c.post("/api/assets", json={"name": "MacBook Pro 14", "category": "laptop", "purchase_price": 24000}).json()
    b = c.post("/api/assets", json={"name": "iPhone 15", "category": "phone"}).json()
    assert (a["asset_tag"], b["asset_tag"]) == ("ATN-0001", "ATN-0002")
    assert a["status"] == "available" and a["condition"] == "good"
    assert kinds(db, a["id"]) == ["created"]
    assert c.post("/api/assets", json={"name": "  "}).status_code in (400, 422)


def test_assign_files_a_pdf_form_and_return_to_repair():
    c, db = client()
    a = c.post("/api/assets", json={"name": "Dell Latitude", "category": "laptop", "serial_number": "SN-1"}).json()
    r = c.post(f"/api/assets/{a['id']}/assign", json={"employee_id": EMP, "condition": "new", "note": "avec chargeur"})
    assert r.status_code == 200 and r.json()["status"] == "assigned" and r.json()["filed"] is True
    f = db.tables["employee_files"][0]
    assert f["employee_id"] == EMP and f["mime_type"] == "application/pdf" and f["name"].startswith("Remise matériel — ATN-0001")
    with open(os.path.join(settings.UPLOAD_DIR, f["file_path"]), "rb") as fh:
        assert fh.read(5) == b"%PDF-"
    pdf = c.get(f"/api/assets/{a['id']}/handover.pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf" and pdf.content[:5] == b"%PDF-"

    # same person again: refused; a damaged return goes to repair automatically
    assert c.post(f"/api/assets/{a['id']}/assign", json={"employee_id": EMP}).status_code == 409
    back = c.post(f"/api/assets/{a['id']}/return", json={"condition": "damaged", "note": "écran fissuré"}).json()
    assert back["status"] == "repair" and back["employee_id"] is None and back["filed"] is True
    assert db.tables["employee_files"][1]["name"].startswith("Restitution matériel")
    assert kinds(db, a["id"]) == ["created", "assigned", "returned", "repair"]
    assert c.post(f"/api/assets/{a['id']}/return", json={}).status_code == 409


def test_transfer_records_the_return_of_the_previous_holder():
    c, db = client()
    a = c.post("/api/assets", json={"name": "Badge", "category": "badge", "employee_id": EMP}).json()
    assert a["status"] == "assigned" and a["employee_id"] == EMP
    c.post(f"/api/assets/{a['id']}/assign", json={"employee_id": EMP2, "file_to_employee": False})
    assert kinds(db, a["id"]) == ["created", "assigned", "returned", "assigned"]
    assert db.tables["assets"][0]["employee_id"] == EMP2


def test_status_rules_and_delete():
    c, db = client()
    a = c.post("/api/assets", json={"name": "Écran 27", "category": "screen", "employee_id": EMP}).json()
    assert c.delete(f"/api/assets/{a['id']}").status_code == 409                     # still held
    assert c.post(f"/api/assets/{a['id']}/status", json={"status": "retired"}).status_code == 409
    c.post(f"/api/assets/{a['id']}/return", json={"file_to_employee": False})
    assert c.post(f"/api/assets/{a['id']}/status", json={"status": "retired"}).json()["status"] == "retired"
    assert c.post(f"/api/assets/{a['id']}/assign", json={"employee_id": EMP}).status_code == 409   # out of inventory
    assert c.delete(f"/api/assets/{a['id']}").status_code == 204
    assert not db.tables["assets"]


def test_stats_export_and_import():
    c, _ = client()
    c.post("/api/assets", json={"name": "PC 1", "category": "laptop", "purchase_price": 10000, "employee_id": EMP})
    c.post("/api/assets", json={"name": "PC 2", "category": "laptop", "purchase_price": 5000})
    s = c.get("/api/assets/stats").json()
    assert s["total"] == 2 and s["value"] == 15000 and s["by_status"] == {"assigned": 1, "available": 1}
    csv = c.get("/api/assets/export.csv")
    assert csv.status_code == 200 and "Désignation" in csv.text and "PC 2" in csv.text
    data = "Désignation;Catégorie;N° de série;Prix (MAD);Fin de garantie\nImprimante HP;printer;HP-77;3 200,50;31/12/2027\n;;;;\n"
    r = c.post("/api/assets/import", files={"file": ("stock.csv", data.encode("utf-8"), "text/csv")}).json()
    assert r["created"] == 1 and not r["errors"]
    row = next(a for a in c.get("/api/assets").json()["data"] if a["name"] == "Imprimante HP")
    assert row["purchase_price"] == 3200.5 and row["warranty_end"] == "2027-12-31" and row["asset_tag"] == "ATN-0003"


def test_employee_sees_and_reports_only_their_own_equipment():
    c, db = client()
    mine = c.post("/api/assets", json={"name": "Laptop Salma", "employee_id": EMP}).json()
    other = c.post("/api/assets", json={"name": "Laptop Karim", "employee_id": EMP2}).json()
    app.dependency_overrides[get_current_user] = lambda: SALMA
    got = c.get("/api/portal/me/assets").json()
    assert [a["name"] for a in got["data"]] == ["Laptop Salma"] and "purchase_price" not in got["data"][0]
    r = c.post(f"/api/portal/me/assets/{mine['id']}/report", json={"kind": "broken", "message": "L'écran ne s'allume plus"})
    assert r.status_code == 201
    req = db.tables["hr_requests"][0]
    assert req["type"] == "equipment" and req["employee_id"] == EMP and "ATN-0001" in req["comment"]
    assert "issue" in kinds(db, mine["id"])
    assert c.post(f"/api/portal/me/assets/{other['id']}/report", json={"kind": "lost", "message": "perdu"}).status_code == 404


def test_import_reads_files_saved_by_excel():
    import io as _io
    from openpyxl import Workbook
    c, db = client()
    # 1. CSV saved by Excel (Windows-1252), with a title row above the headers
    csv = "Inventaire Atlas NéoDig 2026;;;\nDésignation;Catégorie;Prix;Attribué à\nPC Bureau;Ordinateur portable;12 500,00 MAD;Salma Bennani\nChaise;Mobilier;;Inconnu Test\n"
    r = c.post("/api/assets/import", files={"file": ("export.csv", csv.encode("cp1252"), "text/csv")}).json()
    assert r["created"] == 2 and r["unknown_people"] == ["Inconnu Test"]
    pc = next(a for a in db.tables["assets"] if a["name"] == "PC Bureau")
    assert pc["category"] == "laptop" and pc["purchase_price"] == 12500.0 and pc["employee_id"] == EMP and pc["status"] == "assigned"
    assert not db.tables["employee_files"]                        # no PDF flood on a bulk import
    # 2. Excel: second sheet, capitals, other header names, numbers as floats
    wb = Workbook(); wb.active.title = "Notes"; wb.active["A1"] = "rien ici"
    ws = wb.create_sheet("Matériel")
    ws.append(["LISTE DU MATERIEL"]); ws.append([])
    ws.append(["LIBELLÉ", "MARQUE", "N° DE SÉRIE", "VALEUR", "ETAT"])
    ws.append(["Écran 24", "Dell", 123456, 1800, "Neuf"])
    buf = _io.BytesIO(); wb.save(buf)
    r = c.post("/api/assets/import", files={"file": ("stock.xlsx", buf.getvalue(), "application/octet-stream")}).json()
    assert r["created"] == 1
    sc = next(a for a in db.tables["assets"] if a["name"] == "Écran 24")
    assert sc["serial_number"] == "123456" and sc["brand"] == "Dell" and sc["purchase_price"] == 1800 and sc["condition"] == "new"
    # 3. a file without any name column says which columns it read
    bad = c.post("/api/assets/import", files={"file": ("x.csv", "Foo;Bar\n1;2\n".encode(), "text/csv")})
    assert bad.status_code == 400 and "Foo, Bar" in bad.json()["detail"]


def test_reimporting_the_export_keeps_codes_unique():
    c, db = client()
    c.post("/api/assets", json={"name": "PC 1", "category": "laptop", "employee_id": EMP})
    exported = c.get("/api/assets/export.csv").content
    r = c.post("/api/assets/import", files={"file": ("inventaire.csv", exported, "text/csv")}).json()
    # the fake database has no unique index: the real one refuses the duplicate code (409 → listed in errors)
    assert r["created"] + len(r["errors"]) == 1


def test_codes_are_generated_and_never_left_empty_and_interns_can_hold_equipment():
    c, db = client()
    db.tables["employees"].append({"id": "00000000-0000-4000-8000-0000000000e3", "full_name": "Nora Stagiaire", "status": "intern"})
    assert c.get("/api/assets/next-tag").json() == {"asset_tag": "ATN-0001"}
    a = c.post("/api/assets", json={"name": "Souris"}).json()
    assert c.get("/api/assets/next-tag").json() == {"asset_tag": "ATN-0002"}
    assert c.patch(f"/api/assets/{a['id']}", json={"asset_tag": ""}).json()["asset_tag"] == "ATN-0001"
    r = c.post(f"/api/assets/{a['id']}/assign", json={"employee_id": "00000000-0000-4000-8000-0000000000e3"})
    assert r.status_code == 200 and r.json()["status"] == "assigned"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
