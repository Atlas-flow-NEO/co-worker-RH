"""Turn the blanks of a Word / PDF form (« ________ », « ……… ») into template fields.

HR teams write their attestations with blank lines to fill in by hand:
    « M. / Mme ______, titulaire de la CIN n° ______, exerce les fonctions de ______ depuis le ______ »
Each blank is named after the words just before it, so the generated document is the
company's own text with the person's data in place, and nothing else changed.
"""
import html
import re

# A blank: 3+ underscores, or 4+ dots / ellipsis characters (spaces allowed between them).
BLANK = re.compile(r"_{3,}(?:[  ]*_+)*|(?:\.[  ]?){4,}|…{2,}(?:[  ]*…+)*")

# (words just before the blank, field). Checked against the ~60 characters before it,
# accents removed and lowercased; the first match wins, so put the specific phrases first.
_RULES: list[tuple[str, str]] = [
    # the employer (company settings)
    (r"(?:denomination|raison sociale)[^.]{0,40}$", "company"),
    (r"siege (?:social|est situe a)$", "company_address"),
    (r"\brc\b[^.]{0,40}sous le n°$|\brc$|registre de commerce$", "company_rc"),
    (r"\brc de$|immatriculee au rc de$", "company_city"),
    (r"\bice$", "company_ice"),
    (r"rc / ice / if$", "company_ids"),
    (r"\bif$|identifiant fiscal$", "company_if"),
    (r"affiliation a la cnss$|cnss de l.employeur$", "company_cnss"),
    (r"representee? par / qualite$", "signatory_full"),
    (r"representee? par$", "signatory_name"),
    (r"representee? par [^.]{0,60}en (?:sa )?qualite de$", "signatory_title"),
    (r"nom et qualite$", "signatory_full"),
    # the person
    (r"(?:cin|c\.i\.n\.?|carte d.identite nationale|piece d.identite)(?: ou piece d.identite)?\s*(?:n°?|no|numero)?\s*:?$", "cin"),
    (r"\bnee?(?:\s*\(e\))?\s+le$", "birth_date"),
    (r"\bnee?(?:\s*\(e\))?\s+a$", "birth_place"),
    (r"matricule\s*(?:n°?)?$", "matricule"),
    (r"cnss\s*(?:n°?)?$", "cnss_number"),
    (r"soussigne(?:\s*\(e\))?$", "signatory_name"),
    (r"agissant en (?:sa )?qualite de$", "signatory_title"),
    (r"\b(?:m\.?|mr\.?|monsieur|mme\.?|madame|mlle\.?)(?:\s*/\s*(?:m\.?|mr\.?|monsieur|mme\.?|madame|mlle\.?))*$", "full_name"),
    (r"(?:nom (?:et )?prenoms?|prenoms? et nom|nom complet|le nomme|la nommee|l.interesse(?:\s*\(e\))?)$", "full_name"),
    (r"telephone et (?:adresse )?e-?mail$", "phone_email"),
    (r"telephone$", "phone"),
    (r"(?:adresse )?e-?mail$", "email"),
    (r"intitule (?:du poste )?(?:/|et) service$", "position_department"),
    (r"(?:fonctions? de|poste de|en (?:sa )?qualite de|occupe|emploi de|fonction|poste|intitule du poste)$", "position"),
    (r"responsable hierarchique$", "manager"),
    (r"(?:departement|service|direction)$", "department"),
    (r"(?:contrat(?: de travail)?(?: a duree \w+)? de type|type de contrat|nature du contrat)$", "contract_type"),
    (r"(?:prend effet le|date de debut|date de prise de fonctions?|date d.effet)$", "contract_start"),
    (r"(?:prend fin le|date de fin|date d.echeance)$", "contract_end"),
    (r"(?:depuis le|a compter du|a partir du|embauchee?(?:\s*\(e\))? le|date d.embauche|date d.entree)$", "hire_date"),
    (r"salaire[^.]{0,50}(?:fixe a|est de|brut \(mad\)|net \(mad\))$", "salary_amount"),
    (r"(?:salaire|remuneration)[^.]{0,40}(?:de|:)$", "salary"),
    (r"(?:demeurant|domiciliee?(?:\s*\(e\))?|residant|habitant)(?: a| au)?$|adresse$", "address"),
    (r"nationalite$", "nationality"),
    (r"(?:fait|etabli|etablie|delivre|delivree)\s+a$", "company_city"),
    (r"(?:,|^)\s*le$|\bdate$", "today"),
    (r"(?:ref(?:erence)?\.?|n°)\s*(?:n°|no)?$|reference (?:du contrat|rh)$", "reference"),
    (r"\bdu$", "hire_date"),
    (r"(?:jusqu.au|\bau)$", "contract_end"),
]

# What a bracketed placeholder says when the words before it do not tell: « [Nom et prénom] ».
BRACKET = re.compile(r"\[([^\[\]]{2,90})\]")  # Word line breaks may sit inside: « [Numéro de ⏎ CIN] »
_LABELS: list[tuple[str, str]] = [
    (r"^(?:madame|monsieur|mme|m\.?|mr\.?)\s*/\s*(?:madame|monsieur|mme|m\.?|mr\.?|mlle)", "civility"),
    (r"^(?:numero (?:de (?:la )?)?)?(?:cin|carte d.identite)", "cin"),
    (r"^date d.?(?:entree|embauche)", "hire_date"),
    (r"^(?:nom et prenoms?|prenoms? et nom|nom complet)", "full_name"),
    (r"^intitule du poste", "position"),
    (r"^date de debut", "contract_start"),
    (r"^date de fin", "contract_end"),
    (r"^date de signature", "today"),
    (r"^reference", "reference"),
    (r"^cin", "cin"),
]
_COMPILED = [(re.compile(p), f) for p, f in _RULES]
_LABELS_C = [(re.compile(p), f) for p, f in _LABELS]


def field_for_bracket(before: str, label: str) -> str | None:
    """Field of « [label] »: from the words before it, else from the label itself."""
    f = field_for(before)
    if f:
        return f
    lab = _plain(label.replace("\n", " ")).strip()
    for rx, field in _LABELS_C:
        if rx.search(lab):
            return field
    return None


def _plain(s: str) -> str:
    import unicodedata
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", s)


def field_for(before: str) -> str | None:
    """The field a blank stands for, from the text just before it (None if unclear)."""
    ctx = _plain(before)[-70:]
    ctx = re.sub(r"[\s,:;\u00a0]+$", "", ctx)
    for rx, field in _COMPILED:
        if rx.search(ctx):
            return field
    return None


def fill_blanks(body: str) -> tuple[str, list[str]]:
    """Replace each recognised blank by {{field}}. Returns (new body, fields used).

    Blanks whose meaning is unclear are left as they are, so nothing is invented."""
    if not body or not BLANK.search(body):
        return body, []
    out: list[str] = []
    used: list[str] = []
    last = 0
    # the text since the start of the paragraph gives the context of each blank
    for m in BLANK.finditer(body):
        para_start = max(body.rfind("<p", 0, m.start()), body.rfind("<br", 0, m.start()),
                         body.rfind("<td", 0, m.start()), body.rfind("\n", 0, m.start()))
        before = body[max(para_start, 0):m.start()]
        # skip blanks inside a tag or an attribute
        if body.rfind("<", 0, m.start()) > body.rfind(">", 0, m.start()):
            continue
        field = field_for(before)
        if not field:
            continue
        out.append(body[last:m.start()])
        out.append("{{" + field + "}}")
        used.append(field)
        last = m.end()
    out.append(body[last:])
    return "".join(out), sorted(set(used))


_BY_HAND = re.compile(r"(?:signature|paraphe|cachet|visa|lu et approuve)[^.]{0,30}$")


def ai_key(before: str, label: str | None = None) -> str | None:
    """Key of a placeholder the rules do not name (None for lines meant to be filled by hand)."""
    ctx = _plain(before)[-60:].strip()
    if _BY_HAND.search(ctx):
        return None
    return "ai:" + (_plain(label).strip()[:60] if label else ctx[-40:])


def ask_ai(unknown: dict, ctx: dict) -> dict:
    """AI values for unknown placeholders; never fails the generation."""
    if not unknown:
        return {}
    try:
        from app.services.ai_service import fill_placeholders
        return fill_placeholders(unknown, ctx)
    except Exception as e:
        print(f"[documents] AI fill skipped: {e}")
        return {}
