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


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
