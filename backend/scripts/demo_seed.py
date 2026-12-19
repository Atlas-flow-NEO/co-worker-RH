"""Build (or put back) the demo company of the demo instance.

    python scripts/demo_seed.py --yes            # inside the demo backend container, every night by cron

Wipes the demo database and files, then creates « Nova Services SARL »: 6 departments, 26 employees, 5 interns,
leaves, 3 months of payroll, ~30 pieces of equipment, Word templates, requests, trainings, goals and notifications,
plus the 4 demo logins shown on the sign-in page.

It refuses to run unless DEMO_MODE=true, and never against the company's own Supabase project.
"""
import datetime as dt
import os
import random
import shutil
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402

LIVE_PROJECT = "xamnicdqawhxpojoyfab"   # the company's own Atam: never touched
TODAY = dt.date.today()
rnd = random.Random(2026)                # same company every night


def guard() -> None:
    if "--yes" not in sys.argv:
        sys.exit("Ajoutez --yes : ce script efface toute la base de démo.")
    if not settings.DEMO_MODE:
        sys.exit("Refusé : DEMO_MODE n'est pas activé (ce n'est pas l'instance de démo).")
    if LIVE_PROJECT in settings.SUPABASE_URL or LIVE_PROJECT in os.environ.get("DEMO_DATABASE_URL", ""):
        sys.exit("Refusé : c'est la base réelle d'Atlas NéoDig.")
    if not os.environ.get("DEMO_DATABASE_URL"):
        sys.exit("DEMO_DATABASE_URL manquant (chaîne de connexion Postgres de la base de démo).")
    if not settings.DEMO_PASSWORD:
        sys.exit("DEMO_PASSWORD manquant.")


# ── The fictitious company ────────────────────────────────────────────────────
COMPANY = {
    "name": "Nova Services SARL", "sector": "Services numériques", "ice": "002845671000058", "rc": "498321",
    "if": "52148963", "cnss": "8745123", "address": "45, boulevard d'Anfa", "city": "Casablanca",
    "phone": "05 22 48 60 00", "email": "contact@novaservices.ma",
}
DEPARTMENTS = ["Direction", "Ressources humaines", "Finance", "Commercial", "Technique", "Support client"]

# (full name, position, department, salary, contract, years of seniority)
STAFF = [
    ("Karim El Fassi", "Directeur général", "Direction", 42000, "CDI", 9),
    ("Salma Berrada", "Responsable RH", "Ressources humaines", 21000, "CDI", 6),
    ("Hajar Lahlou", "Chargée de recrutement", "Ressources humaines", 11000, "CDI", 2),
    ("Mehdi Bennani", "Gestionnaire paie", "Ressources humaines", 12500, "CDI", 4),
    ("Nadia Cherkaoui", "Directrice financière", "Finance", 32000, "CDI", 7),
    ("Omar Tazi", "Comptable", "Finance", 11500, "CDI", 3),
    ("Rania Idrissi", "Contrôleuse de gestion", "Finance", 15000, "CDD", 1),
    ("Yassine Alaoui", "Directeur commercial", "Commercial", 30000, "CDI", 5),
    ("Sara Benjelloun", "Ingénieure commerciale", "Commercial", 16000, "CDI", 3),
    ("Anas Kettani", "Commercial terrain", "Commercial", 9500, "CDI", 2),
    ("Meryem Sqalli", "Chargée marketing", "Commercial", 12000, "CDD", 1),
    ("Hamza Ouazzani", "Business developer", "Commercial", 13500, "CDI", 1),
    ("Youssef Amrani", "Développeur full-stack", "Technique", 17000, "CDI", 3),
    ("Amine Chraibi", "Responsable technique", "Technique", 28000, "CDI", 6),
    ("Ilham Fikri", "Développeuse front-end", "Technique", 15500, "CDI", 2),
    ("Reda Mansouri", "Ingénieur DevOps", "Technique", 19000, "CDI", 4),
    ("Zineb Rami", "Data analyst", "Technique", 14500, "CDI", 1),
    ("Badr Haddad", "Développeur back-end", "Technique", 16000, "CDD", 1),
    ("Soukaina Naciri", "UX designer", "Technique", 13000, "CDI", 2),
    ("Adil Lamrani", "Administrateur systèmes", "Technique", 14000, "CDI", 5),
    ("Khadija Ziani", "Responsable support", "Support client", 15000, "CDI", 4),
    ("Hicham Bouzid", "Technicien support", "Support client", 8500, "CDI", 2),
    ("Loubna Essaidi", "Chargée de clientèle", "Support client", 8000, "CDI", 1),
    ("Tarik Belghiti", "Technicien support", "Support client", 8500, "CDD", 1),
    ("Fatima Zahra Kadiri", "Assistante de direction", "Direction", 10000, "CDI", 8),
    ("Nabil Sefrioui", "Juriste", "Direction", 18000, "CDI", 3),
]
INTERNS = [
    ("Imane Tazi", "Stagiaire RH", "Ressources humaines", "ENCG Casablanca", "Stage PFE"),
    ("Ayoub Mernissi", "Stagiaire développeur", "Technique", "ENSIAS", "Stage PFE"),
    ("Chaimae Alami", "Stagiaire marketing", "Commercial", "ISCAE", "Stage d'observation"),
    ("Othmane Jebli", "Stagiaire data", "Technique", "EMI", "Stage pré-embauche"),
    ("Salwa Benkirane", "Stagiaire finance", "Finance", "ENCG Settat", "Stage PFE"),
]
LOGINS = {  # demo login → employee record it belongs to, and its Atam role
    "rh": ("Salma Berrada", "rh"),
    "direction": ("Karim El Fassi", "admin"),
    "employe": ("Youssef Amrani", None),
    "stagiaire": ("Imane Tazi", None),
}
DOMAIN = "demo.atlasneodig.com"
CITIES = ["Casablanca", "Rabat", "Mohammedia", "Casablanca", "Casablanca", "Marrakech"]


def slug(name: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return ".".join(s.split())


def cin() -> str:
    return rnd.choice(["BE", "BK", "BJ", "BH", "AB", "EE"]) + str(rnd.randint(100000, 999999))


def phone() -> str:
    return f"06 {rnd.randint(10, 99)} {rnd.randint(10, 99)} {rnd.randint(10, 99)} {rnd.randint(10, 99)}"


def months_ago(n: int, day: int = 1) -> dt.date:
    y, m = TODAY.year, TODAY.month - n
    while m <= 0:
        m += 12
        y -= 1
    return dt.date(y, m, min(day, 28))


# ── Steps ─────────────────────────────────────────────────────────────────────
def reset_auth(sb) -> dict[str, str]:
    """Delete every demo login and create the 4 fixed ones again. Returns {login: user_id}."""
    page = 1
    while True:
        users = sb.auth.admin.list_users(page=page, per_page=200)
        if not users:
            break
        for u in users:
            if (u.email or "").endswith("@" + DOMAIN):
                sb.auth.admin.delete_user(u.id)
        if len(users) < 200:
            break
        page += 1
    ids = {}
    for login, (name, _) in LOGINS.items():
        res = sb.auth.admin.create_user({
            "email": f"{login}@{DOMAIN}", "password": settings.DEMO_PASSWORD, "email_confirm": True,
            "user_metadata": {"full_name": name}, "app_metadata": {"atam": True},
        })
        ids[login] = res.user.id
    return ids


def wipe(cur) -> None:
    cur.execute("select table_name from information_schema.tables where table_schema='rh' and table_type='BASE TABLE'")
    tables = [r[0] for r in cur.fetchall()]
    cur.execute("TRUNCATE " + ", ".join(f'rh."{t}"' for t in tables) + " RESTART IDENTITY CASCADE")
    up = Path(settings.UPLOAD_DIR)
    if up.exists():
        for child in up.iterdir():
            shutil.rmtree(child, ignore_errors=True) if child.is_dir() else child.unlink(missing_ok=True)


def insert(cur, table: str, row: dict) -> None:
    cols = list(row)
    cur.execute(
        f'INSERT INTO rh."{table}" ({", ".join(cols)}) VALUES ({", ".join(["%s"] * len(cols))})',
        [psycopg_json(v) for v in row.values()],
    )


def psycopg_json(v):
    from psycopg2.extras import Json
    return Json(v) if isinstance(v, dict) or (isinstance(v, list) and v and isinstance(v[0], dict)) else v


def word_templates(cur) -> None:
    """Three company templates written as Word files with blanks, like an HR team would."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, RGBColor
    from app.services.docx_fill import docx_fields
    from app.services.pdf_template_extractor import extract_pdf_template

    def base(title: str) -> "Document":
        d = Document()
        st = d.styles["Normal"]
        st.font.name, st.font.size = "Arial", Pt(11)
        sec = d.sections[0]
        sec.header.is_linked_to_previous = False
        h = sec.header.paragraphs[0]
        r = h.add_run("NOVA SERVICES")
        r.bold, r.font.size, r.font.color.rgb = True, Pt(16), RGBColor(0x0E, 0x6F, 0x84)
        h.add_run("\n45, boulevard d'Anfa · Casablanca · contact@novaservices.ma").font.size = Pt(8.5)
        f = sec.footer.paragraphs[0]
        f.text = "Nova Services SARL · RC 498321 · ICE 002845671000058 · CNSS 8745123"
        f.alignment = WD_ALIGN_PARAGRAPH.CENTER
        f.runs[0].font.size = Pt(8)
        t = d.add_paragraph()
        t.alignment = WD_ALIGN_PARAGRAPH.CENTER
        tr = t.add_run(title)
        tr.bold, tr.font.size = True, Pt(18)
        d.add_paragraph()
        return d

    def save(d, code: str, name: str, category: str, target: str) -> None:
        import io
        buf = io.BytesIO()
        d.save(buf)
        data = buf.getvalue()
        rel = f"templates/{code}.docx"
        path = Path(settings.UPLOAD_DIR) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        row = {"id": str(uuid.uuid4()), "code": code, "name_fr": name, "name_en": name, "name_ar": name,
               "category": category, "body_template": extract_pdf_template(data, code + ".docx"),
               "variables": docx_fields(data), "is_active": True, "source_path": rel}
        if has_target:
            row["target_type"] = target
        insert(cur, "document_templates", row)

    cur.execute("select 1 from information_schema.columns where table_schema='rh' and table_name='document_templates' and column_name='target_type'")
    has_target = bool(cur.fetchone())

    d = base("ATTESTATION DE TRAVAIL")
    d.add_paragraph("Réf. ____________________\tFait à ____________________, le ____________________")
    d.add_paragraph()
    d.add_paragraph("Je soussigné(e), ________________________, agissant en qualité de ________________________ "
                    "de la société Nova Services SARL, atteste que :")
    p = d.add_paragraph()
    p.add_run("M. / Mme ________________________").bold = True
    p.add_run(", titulaire de la CIN n° ____________, est employé(e) au sein de notre société en qualité de "
              "________________________ depuis le ____________, dans le cadre d'un contrat de type ________.")
    d.add_paragraph("Cette attestation est délivrée à l'intéressé(e) pour servir et valoir ce que de droit.")
    d.add_paragraph()
    s = d.add_paragraph("Signature et cachet")
    s.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    save(d, "demo_attestation_travail", "Attestation de travail", "attestation", "employee")

    d = base("CONTRAT DE TRAVAIL À DURÉE INDÉTERMINÉE")
    d.add_paragraph("Entre les soussignés :").runs[0].bold = True
    d.add_paragraph("Nova Services SARL, dont le siège est situé à ________________________, immatriculée au RC "
                    "de [ville] sous le n° [numéro], ICE [numéro], représentée par [nom et prénom], en qualité de "
                    "[fonction], ci-après « l'Employeur ».")
    d.add_paragraph("Et [Nom et prénom], titulaire de la CIN n° [numéro], demeurant à [adresse], ci-après « le Salarié ».")
    for title, text in [
        ("Article 1 — Engagement", "Le Salarié est engagé à compter du [date de début] en qualité de [intitulé du poste], "
                                   "au sein du service [service]."),
        ("Article 2 — Rémunération", "Le salaire de base mensuel brut est fixé à [montant] MAD."),
        ("Article 3 — Période d'essai", "Le contrat est conclu sous réserve d'une période d'essai de trois mois."),
        ("Article 4 — Lieu de travail", "Le Salarié exerce ses fonctions au siège de la société, à Casablanca."),
    ]:
        d.add_paragraph().add_run(title).bold = True
        d.add_paragraph(text)
    d.add_paragraph("Fait à ____________________, le ____________________, en deux exemplaires.")
    tb = d.add_table(rows=1, cols=2)
    tb.cell(0, 0).text = "Pour l'Employeur\nSignature ____________________"
    tb.cell(0, 1).text = "Le Salarié\nSignature ____________________"
    save(d, "demo_contrat_cdi", "Contrat de travail CDI", "contrat", "employee")

    d = base("ATTESTATION DE STAGE")
    d.add_paragraph("La société Nova Services SARL atteste par la présente que")
    p = d.add_paragraph()
    p.add_run("[Madame / Monsieur] [Nom et prénom]").bold = True
    p.add_run(", titulaire de la CIN n° [numéro], a effectué un stage au sein de notre société du "
              "[date de début] au [date de fin], en qualité de [intitulé du poste].")
    d.add_paragraph("Cette attestation est délivrée à l'intéressé(e) pour servir et valoir ce que de droit.")
    d.add_paragraph("Fait à ____________________, le ____________________")
    save(d, "demo_attestation_stage", "Attestation de stage", "attestation", "intern")


def seed(cur, logins: dict[str, str]) -> None:
    rh_user = logins["rh"]
    insert(cur, "app_settings", {"key": "company", "value": COMPANY, "updated_by": None})
    for cid, name in [("cdi", "CDI"), ("cdd", "CDD"), ("anapec", "ANAPEC"), ("freelance", "Freelance")]:
        insert(cur, "contract_types", {"id": cid, "name": name, "is_active": True})

    dept_ids = {}
    for name in DEPARTMENTS:
        dept_ids[name] = str(uuid.uuid4())
        insert(cur, "departments", {"id": dept_ids[name], "name": name, "description": f"Service {name.lower()}"})

    for name, (y, m, d) in [("Nouvel an", (1, 1, 1)), ("Manifeste de l'indépendance", (1, 1, 11)),
                            ("Fête du travail", (5, 5, 1)), ("Fête du Trône", (7, 7, 30)),
                            ("Marche verte", (11, 11, 6)), ("Fête de l'indépendance", (11, 11, 18))]:
        insert(cur, "holidays", {"name": name, "date": dt.date(TODAY.year, m, d), "is_recurring": True})

    emp_ids: dict[str, str] = {}
    head = {"Direction": "Karim El Fassi", "Ressources humaines": "Salma Berrada", "Finance": "Nadia Cherkaoui",
            "Commercial": "Yassine Alaoui", "Technique": "Amine Chraibi", "Support client": "Khadija Ziani"}
    for i, (name, pos, dept, sal, contract, years) in enumerate(STAFF):
        eid = str(uuid.uuid4())
        emp_ids[name] = eid
        hire = dt.date(TODAY.year - years, rnd.randint(1, 12), rnd.randint(1, 28))
        if i == 18:                                   # a recent hire, for the onboarding scenario
            hire = TODAY - dt.timedelta(days=12)
        login = next((k for k, (n, _) in LOGINS.items() if n == name), None)
        insert(cur, "employees", {
            "id": eid, "full_name": name, "cin": cin(), "matricule": f"NS-{i + 1:03d}",
            "email": f"{login}@{DOMAIN}" if login else f"{slug(name)}@novaservices.ma", "phone": phone(),
            "position": pos, "department": dept, "status": "active", "hire_date": hire, "contract_type": contract,
            "contract_start": hire, "contract_end": hire + dt.timedelta(days=365) if contract == "CDD" else None,
            "salary": sal, "birth_date": dt.date(rnd.randint(1975, 2000), rnd.randint(1, 12), rnd.randint(1, 28)),
            "address": f"{rnd.randint(2, 180)}, rue {rnd.choice(['Ibn Batouta', 'Al Massira', 'Moulay Youssef', 'Zerktouni', 'Hassan II'])}",
            "city": rnd.choice(CITIES), "nationality": "Marocaine",
            "manager": head[dept] if head[dept] != name else ("Karim El Fassi" if name != "Karim El Fassi" else None),
            "cnss_number": str(rnd.randint(100000000, 199999999)),
            "skills": rnd.sample(["Communication", "Gestion de projet", "Excel", "Python", "React", "Négociation",
                                  "SQL", "Power BI", "Anglais", "Leadership"], 3),
            "languages": ["Arabe", "Français", "Anglais"], "custom_fields": {"gender": "F" if name.split()[0] in
                {"Salma", "Hajar", "Nadia", "Rania", "Sara", "Meryem", "Ilham", "Zineb", "Soukaina", "Khadija", "Loubna", "Fatima"} else "M"},
            "created_by": rh_user,
        })
    for name, pos, dept, school, kind in INTERNS:
        eid = str(uuid.uuid4())
        emp_ids[name] = eid
        start = TODAY - dt.timedelta(days=rnd.randint(20, 60))
        login = next((k for k, (n, _) in LOGINS.items() if n == name), None)
        insert(cur, "employees", {
            "id": eid, "full_name": name, "cin": cin(),
            "email": f"{login}@{DOMAIN}" if login else f"{slug(name)}@etu.ma", "phone": phone(),
            "position": pos, "department": dept, "status": "intern", "contract_type": "Stage",
            "internship_start": start, "internship_end": start + dt.timedelta(days=rnd.choice([60, 90, 120])),
            "school": school, "internship_type": kind, "internship_status": "En cours", "manager": head[dept],
            "city": "Casablanca", "nationality": "Marocaine", "remuneration": rnd.choice([1500, 2000, 3000]),
            "custom_fields": {"gender": "F" if name.split()[0] in {"Imane", "Chaimae", "Salwa"} else "M"},
            "created_by": rh_user,
        })

    for login, (name, role) in LOGINS.items():
        uid = logins[login]
        insert(cur, "profiles", {"user_id": uid, "full_name": name, "email": f"{login}@{DOMAIN}",
                                 "first_name": name.split()[0], "last_name": " ".join(name.split()[1:])})
        if role:
            insert(cur, "user_roles", {"user_id": uid, "role": role})

    # Leaves: past, current, next week (for « qui est en congé la semaine prochaine ? ») and pending ones
    staff = [s[0] for s in STAFF]
    plans = [(-40, 5, "annual", "approved"), (-20, 3, "sick", "approved"), (-3, 5, "annual", "approved"),
             (0, 2, "personal", "approved"), (7, 5, "annual", "approved"), (8, 3, "annual", "approved"),
             (9, 1, "personal", "pending"), (14, 10, "annual", "pending"), (21, 5, "annual", "pending"),
             (-60, 2, "sick", "approved"), (30, 3, "annual", "rejected"), (10, 2, "unpaid", "pending")]
    for off, days, kind, status in plans:
        who = rnd.choice(staff[2:])
        start = TODAY + dt.timedelta(days=off)
        insert(cur, "leave_requests", {
            "employee_id": emp_ids[who], "type": kind, "start_date": start, "end_date": start + dt.timedelta(days=days - 1),
            "days": days, "status": status, "reason": {"annual": "Congé annuel", "sick": "Arrêt maladie",
                                                     "personal": "Raison familiale", "unpaid": "Congé sans solde"}[kind],
            "created_by": rh_user, "reviewed_by": rh_user if status != "pending" else None,
        })
    insert(cur, "leave_requests", {"employee_id": emp_ids["Youssef Amrani"], "type": "annual",
                                   "start_date": TODAY + dt.timedelta(days=18), "end_date": TODAY + dt.timedelta(days=22),
                                   "days": 5, "status": "pending", "reason": "Vacances en famille"})
    for name in staff:
        insert(cur, "leave_balances", {"employee_id": emp_ids[name], "year": TODAY.year, "annual_total": 18,
                                       "annual_used": rnd.randint(0, 12), "sick_total": 10, "sick_used": rnd.randint(0, 3),
                                       "personal_total": 3, "personal_used": rnd.randint(0, 2)})

    # Payroll: 3 months (2 paid, the current one in draft)
    for n, status in [(2, "paid"), (1, "paid"), (0, "draft")]:
        month = months_ago(n)
        for name, _, _, sal, _, _ in STAFF:
            bonus = rnd.choice([0, 0, 0, 500, 1000, 1500])
            gross = sal + bonus
            cnss = round(min(gross, 6000) * 0.0448, 2)
            amo = round(gross * 0.0226, 2)
            taxable = (gross - cnss - amo) * 12
            ir = round(max(0, (taxable * 0.34 - 24400) / 12) if taxable > 180000 else max(0, (taxable * 0.2 - 8000) / 12), 2)
            insert(cur, "payroll_records", {
                "employee_id": emp_ids[name], "month": month.month, "year": month.year, "base_salary": sal,
                "bonuses": bonus, "deductions": 0, "cnss_deduction": cnss, "amo_deduction": amo, "ir_deduction": ir,
                "cnss": cnss, "ir": ir, "gross_salary": gross, "net_salary": round(gross - cnss - amo - ir, 2),
                "status": status, "paid_at": dt.datetime.combine(month.replace(day=28), dt.time(10)) if status == "paid" else None,
                "created_by": rh_user,
            })

    # Equipment
    gear = [("laptop", "MacBook Pro 14", "Apple", 24000), ("laptop", "ThinkPad T14", "Lenovo", 14500),
            ("laptop", "Latitude 5440", "Dell", 13000), ("screen", "Écran 27\" UltraSharp", "Dell", 3800),
            ("phone", "iPhone 15", "Apple", 11000), ("phone", "Galaxy A55", "Samsung", 4200),
            ("tablet", "iPad Air", "Apple", 7900), ("printer", "LaserJet Pro", "HP", 3500),
            ("badge", "Badge d'accès", "Nova", 80), ("furniture", "Fauteuil ergonomique", "Steelcase", 4500)]
    tag = 0
    holders = rnd.sample(staff, 18)
    for i in range(30):
        cat, model, brand, price = gear[i % len(gear)] if i < 20 else rnd.choice(gear[:6])
        tag += 1
        holder = holders[i] if i < len(holders) else None
        status = "assigned" if holder else ("repair" if i == 25 else "available")
        bought = TODAY - dt.timedelta(days=rnd.randint(60, 1100))
        warranty = bought + dt.timedelta(days=730)
        if i == 3:
            warranty = TODAY + dt.timedelta(days=20)      # an alert on the dashboard
        aid = str(uuid.uuid4())
        insert(cur, "assets", {
            "id": aid, "name": model, "category": cat, "brand": brand, "model": model,
            "serial_number": f"{brand[:2].upper()}{rnd.randint(10000000, 99999999)}", "asset_tag": f"ATN-{tag:04d}",
            "employee_id": emp_ids[holder] if holder else None, "status": status,
            "assigned_at": dt.datetime.combine(bought + dt.timedelta(days=5), dt.time(9)) if holder else None,
            "location": "Siège Casablanca", "condition": "new" if i % 4 == 0 else "good", "purchase_date": bought,
            "purchase_price": price, "supplier": rnd.choice(["Microchoix", "Disway", "Dataplus"]), "warranty_end": warranty,
        })
        insert(cur, "asset_events", {"asset_id": aid, "kind": "created", "actor_name": "Salma Berrada", "note": "Inventaire initial"})
        if holder:
            insert(cur, "asset_events", {"asset_id": aid, "kind": "assigned", "employee_id": emp_ids[holder],
                                         "condition": "good", "actor_name": "Salma Berrada"})

    # Requests waiting for HR
    insert(cur, "hr_requests", {"employee_id": emp_ids["Youssef Amrani"], "type": "equipment", "request_type": "equipment",
                                "status": "pending", "comment": "L'écran externe ne s'allume plus depuis ce matin."})
    insert(cur, "document_requests", {"employee_id": emp_ids["Sara Benjelloun"], "doc_type": "attestation_travail",
                                      "comment": "Pour un dossier de crédit bancaire.", "status": "pending"})
    insert(cur, "document_requests", {"employee_id": emp_ids["Hicham Bouzid"], "doc_type": "attestation_salaire",
                                      "comment": "Dossier de location.", "status": "pending"})

    # Trainings and goals
    trainings = []
    for title, cat, prov, hours, cost in [("Excel avancé", "Bureautique", "Cegos Maroc", 14, 3500),
                                          ("Management d'équipe", "Management", "HEM Executive", 21, 9000),
                                          ("Cybersécurité : les bons réflexes", "Sécurité", "Interne", 4, 0),
                                          ("Anglais professionnel", "Langues", "British Council", 30, 6000),
                                          ("Power BI", "Data", "Microsoft Learn", 16, 2500)]:
        tid = str(uuid.uuid4())
        trainings.append(tid)
        insert(cur, "training_catalog", {"id": tid, "title": title, "category": cat, "provider": prov,
                                         "duration_hours": hours, "cost_dh": cost, "is_active": True,
                                         "description": f"Formation {title.lower()}."})
    for name in rnd.sample(staff, 10):
        st = rnd.choice(["planned", "in_progress", "completed"])
        insert(cur, "employee_trainings", {"employee_id": emp_ids[name], "training_id": rnd.choice(trainings), "status": st,
                                           "score": rnd.randint(12, 19) if st == "completed" else None})
    for name in rnd.sample(staff, 8):
        insert(cur, "performance_goals", {"employee_id": emp_ids[name], "title": rnd.choice([
            "Réduire le délai de réponse client", "Lancer le nouveau portail", "Atteindre l'objectif commercial T4",
            "Automatiser le reporting mensuel", "Former deux nouveaux collègues"]), "status": rnd.choice(["active", "completed"]),
            "progress": rnd.choice([20, 45, 60, 80, 100]), "due_date": TODAY + dt.timedelta(days=rnd.randint(15, 120))})

    # Onboarding of the recent hire
    recent = STAFF[18][0]
    insert(cur, "employee_onboarding", {"employee_id": emp_ids[recent], "phase": "day30", "buddy_name": "Ilham Fikri",
                                        "buddy_email": "ilham.fikri@novaservices.ma", "contract_signed": True,
                                        "plan_30": {"items": ["Accès aux outils", "Présentation des équipes", "Premier projet"]}})

    # Recruitment ads
    for poste, exp in [("Développeur React / Node.js", "2 à 4 ans"), ("Chargé(e) de clientèle bilingue", "1 an")]:
        insert(cur, "recruitment_ads", {"poste": poste, "experience": exp, "is_active": True,
                                        "competences": "Rigueur, esprit d'équipe, communication",
                                        "description": f"Nova Services recrute un(e) {poste}.",
                                        "contenu": f"Rejoignez Nova Services en tant que {poste} à Casablanca."})

    # A few notifications for the HR login
    for title, msg, link in [("Demande de congé", "Youssef Amrani demande 5 jours de congé.", "/app/leaves"),
                             ("Problème de matériel", "Youssef Amrani signale un écran en panne.", "/app/requests"),
                             ("Garantie bientôt expirée", "La garantie de l'écran ATN-0004 expire dans 20 jours.", "/app/inventory")]:
        insert(cur, "notifications", {"user_id": rh_user, "title": title, "message": msg, "type": "info",
                                      "is_read": False, "link": link})


def main() -> None:
    guard()
    import psycopg2
    from app.database import get_supabase
    sb = get_supabase()
    conn = psycopg2.connect(os.environ["DEMO_DATABASE_URL"])
    try:
        with conn, conn.cursor() as cur:   # rh rows point to the logins: empty them first
            wipe(cur)
        logins = reset_auth(sb)
        with conn, conn.cursor() as cur:
            seed(cur, logins)
            word_templates(cur)
            cur.execute("NOTIFY pgrst, 'reload schema'")
    finally:
        conn.close()
    print(f"Démo prête : {len(STAFF)} employés, {len(INTERNS)} stagiaires, 4 comptes @{DOMAIN}.")


if __name__ == "__main__":
    main()
