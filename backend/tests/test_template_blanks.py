"""Word forms with blanks (« ____ ») become documents filled with the person's data."""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.template_blanks import fill_blanks  # noqa: E402

ATTESTATION = (
    "<p>Réf. ____________________\tFait à ____________________, le ____________________</p>"
    "<p>ATTESTATION DE TRAVAIL</p>"
    "<p>Je soussigné(e), ________________________, agissant en qualité de ________________ pour la société Atlas NéoDig.</p>"
    "<p><strong>M. / Mme ______________________</strong>, titulaire de la CIN n° ____________, exerce au sein de notre "
    "société les fonctions de ______________________ depuis le ____________, dans le cadre d’un contrat de travail de type ________.</p>"
    "<p>Signature ____________________</p>"
)


def test_each_blank_gets_its_field():
    body, used = fill_blanks(ATTESTATION)
    assert used == ["cin", "company_city", "contract_type", "full_name", "hire_date", "position",
                    "reference", "signatory_name", "signatory_title", "today"]
    assert "M. / Mme {{full_name}}</strong>" in body and "CIN n° {{cin}}" in body
    assert "fonctions de {{position}} depuis le {{hire_date}}" in body
    assert "Signature ____________________" in body          # signature lines stay blank, to be signed by hand


def test_word_file_keeps_its_header_logo_and_is_filled():
    from docx import Document
    from docx.shared import Cm
    from PIL import Image
    from app.services.pdf_template_extractor import extract_pdf_template
    from app.routers.generate import build_context, render_template

    logo = io.BytesIO()
    Image.new("RGB", (40, 20), (200, 240, 60)).save(logo, "PNG")
    logo.seek(0)
    doc = Document()
    doc.sections[0].header.is_linked_to_previous = False
    doc.sections[0].header.paragraphs[0].add_run().add_picture(logo, width=Cm(3))
    doc.sections[0].header.add_paragraph("Atlas NéoDig — Casablanca")
    for line in ATTESTATION.replace("<strong>", "").replace("</strong>", "").split("</p>"):
        if line:
            doc.add_paragraph(line.replace("<p>", ""))
    buf = io.BytesIO()
    doc.save(buf)

    tpl = extract_pdf_template(buf.getvalue(), "attestation.docx")
    assert '<img src="data:image/png;base64,' in tpl and "Atlas NéoDig — Casablanca" in tpl
    assert "{{full_name}}" in tpl and "{{cin}}" in tpl

    emp = {"id": "e1", "full_name": "Mohamed Gridda", "cin": "BK123456", "position": "Développeur",
           "hire_date": "2024-03-01", "contract_type": "CDI"}
    out = render_template(tpl, build_context(emp, signer={"full_name": "Abdellah Taimour"}))
    for value in ("Mohamed Gridda", "BK123456", "Développeur", "01/03/2024", "CDI", "Abdellah Taimour", "Casablanca"):
        assert value in out, value
    assert "ATTESTATION DE TRAVAIL" in out and out.count("ATTESTATION DE TRAVAIL") == 1


def test_word_file_is_filled_in_place_keeping_its_formatting():
    from docx import Document
    from docx.shared import Pt
    from app.services.docx_fill import fill_docx, docx_fields

    doc = Document()
    doc.sections[0].header.is_linked_to_previous = False
    doc.sections[0].header.paragraphs[0].text = "Réf. ________________"
    p = doc.add_paragraph()
    r1 = p.add_run("M. / Mme ")
    r1.bold = True
    r2 = p.add_run("_________")          # Word often splits a blank over several runs
    r2.bold = True
    r2.font.size = Pt(14)
    p.add_run("______, titulaire de la CIN n° ____________, depuis le {{hire_date}}.")
    t = doc.add_table(rows=1, cols=2)
    t.cell(0, 0).text = "Fonctions de ______________"
    t.cell(0, 1).text = "Signature ______________"
    buf = io.BytesIO()
    doc.save(buf)

    assert docx_fields(buf.getvalue()) == ["cin", "full_name", "hire_date", "position", "reference"]
    out = Document(io.BytesIO(fill_docx(buf.getvalue(), use_ai=False, ctx={
        "full_name": "Mohamed Gridda", "cin": "BK123456", "hire_date": "01/03/2024", "position": "Développeur", "reference": "RH/2026/E1"})))
    para = out.paragraphs[0]
    assert para.text == "M. / Mme Mohamed Gridda, titulaire de la CIN n° BK123456, depuis le 01/03/2024."
    assert para.runs[1].text == "Mohamed Gridda" and para.runs[1].bold and para.runs[1].font.size == Pt(14)
    assert out.tables[0].cell(0, 0).text == "Fonctions de Développeur"
    assert out.tables[0].cell(0, 1).text == "Signature ______________"      # signed by hand
    assert out.sections[0].header.paragraphs[0].text == "Réf. RH/2026/E1"


def test_contract_brackets_and_form_lines_name_the_right_person():
    from docx import Document
    from app.services.docx_fill import fill_docx
    doc = Document()
    doc.add_paragraph("Atlas NéoDig, immatriculée au RC de [ville] sous le n° [numéro], ICE [numéro], représentée par "
                      "[nom et prénom], en qualité de [fonction]. [Nom et prénom], titulaire de la CIN n° [numéro].")
    doc.add_paragraph("Nom et prénom  \t")
    doc.add_paragraph("RC / ICE / IF  \t")
    doc.add_paragraph("Durée de l’essai  \t")
    buf = io.BytesIO()
    doc.save(buf)
    ctx = {"company_city": "Casablanca", "company_rc": "123", "company_ice": "0099", "signatory_name": "A. Taimour",
           "signatory_title": "DRH", "signatory_full": "A. Taimour, DRH", "full_name": "Mohamed Gridda", "cin": "BK1",
           "company_ids": "RC 123 / ICE 0099"}
    out = Document(io.BytesIO(fill_docx(buf.getvalue(), ctx, use_ai=False)))
    assert out.paragraphs[0].text == ("Atlas NéoDig, immatriculée au RC de Casablanca sous le n° 123, ICE 0099, représentée par "
                                      "A. Taimour, en qualité de DRH. Mohamed Gridda, titulaire de la CIN n° BK1.")
    assert out.paragraphs[1].text == "Nom et prénom  \tMohamed Gridda"
    assert out.paragraphs[2].text == "RC / ICE / IF  \tRC 123 / ICE 0099"
    assert out.paragraphs[3].text == "Durée de l’essai  \t"            # unknown: left for the HR team


def test_bracket_cut_over_two_lines_and_intern_dates():
    from docx import Document
    from app.services.docx_fill import fill_docx
    from app.routers.generate import build_context
    doc = Document()
    doc.add_paragraph("[Madame / Monsieur] TAIMOUR Abdellah, titulaire de la CIN n° [Numéro de")
    doc.add_paragraph("CIN], a effectué un stage du [Date de début] au [Date de")
    doc.add_paragraph("fin], en qualité de stagiaire.")
    buf = io.BytesIO()
    doc.save(buf)
    emp = {"id": "e1", "full_name": "TAIMOUR Abdellah", "status": "intern", "cin": "BK1",
           "internship_start": "2026-07-01", "internship_end": "2026-09-30", "custom_fields": {"gender": "M"}}
    out = Document(io.BytesIO(fill_docx(buf.getvalue(), build_context(emp), use_ai=False)))
    assert [p.text for p in out.paragraphs] == [
        "Monsieur TAIMOUR Abdellah, titulaire de la CIN n° BK1,",
        "a effectué un stage du 01/07/2026 au 30/09/2026,",
        "en qualité de stagiaire.",
    ]


def test_editing_a_generated_word_file_keeps_the_formatting_around():
    from docx import Document
    from app.services.docx_fill import docx_paragraphs, edit_docx
    doc = Document()
    p = doc.add_paragraph()
    p.add_run("Monsieur TAIMOUR Abdellah").bold = True
    p.add_run(", titulaire de la CIN n° BK1, en qualité de stagiaire.")
    buf = io.BytesIO()
    doc.save(buf)
    assert docx_paragraphs(buf.getvalue()) == ["Monsieur TAIMOUR Abdellah, titulaire de la CIN n° BK1, en qualité de stagiaire."]
    out = Document(io.BytesIO(edit_docx(buf.getvalue(), {0: "Monsieur TAIMOUR Abdellah, titulaire de la CIN n° BK1, en qualité de développeur web."})))
    runs = out.paragraphs[0].runs
    assert runs[0].text == "Monsieur TAIMOUR Abdellah" and runs[0].bold
    assert runs[1].text == ", titulaire de la CIN n° BK1, en qualité de développeur web."


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
