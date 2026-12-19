"""E-mails sent by Atam itself (access / password links), through the company mail server.

Two ways, chosen from the settings:
- MAIL_USERNAME + MAIL_PASSWORD set: authenticated submission (MAIL_SERVER:MAIL_PORT, STARTTLS or SSL) — can reach any address.
- otherwise: direct delivery to the company mail server on port 25. That server is the final destination for the company
  domain, so it accepts mail for its own mailboxes without a password. Atam accounts are company addresses only
  (ALLOWED_EMAIL_DOMAINS), so this is enough for every account e-mail.
"""
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from html import escape

from fastapi import HTTPException
from loguru import logger

from app.config import settings


def send(to: str, subject: str, text: str, html: str) -> None:
    if settings.DEMO_MODE:
        logger.info(f"[demo] e-mail not sent to {to}: {subject}")  # demo instance: nothing leaves it
        return
    msg = EmailMessage()
    msg["From"] = formataddr((settings.MAIL_FROM_NAME, settings.MAIL_FROM))
    msg["To"] = to
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid(domain=settings.MAIL_FROM.rsplit("@", 1)[-1])
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    try:
        if settings.MAIL_USERNAME and settings.MAIL_PASSWORD:
            if settings.MAIL_SSL_TLS:
                s = smtplib.SMTP_SSL(settings.MAIL_SERVER, settings.MAIL_PORT, timeout=20, context=ssl.create_default_context())
            else:
                s = smtplib.SMTP(settings.MAIL_SERVER, settings.MAIL_PORT, timeout=20)
                if settings.MAIL_STARTTLS:
                    s.starttls(context=ssl.create_default_context())
            s.login(settings.MAIL_USERNAME, settings.MAIL_PASSWORD)
        else:
            s = smtplib.SMTP(settings.MAIL_SERVER, 25, timeout=20)
            s.ehlo()
            if s.has_extn("starttls"):
                ctx = ssl.create_default_context()
                ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE  # opportunistic, as between mail servers
                s.starttls(context=ctx)
        with s:
            s.send_message(msg)
        logger.info(f"[MAIL] '{subject}' sent to {to}")
    except Exception as e:
        logger.error(f"[MAIL] sending '{subject}' to {to} failed: {e}")
        raise HTTPException(status_code=502, detail=f"L'e-mail n'a pas pu être envoyé : {e}")


def _layout(title: str, intro: str, button: str, link: str, outro: str) -> str:
    return f"""<!doctype html><html><body style="margin:0;background:#f1f6f7;font-family:Segoe UI,Arial,sans-serif;color:#0f262e">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:32px 12px">
<table role="presentation" width="520" cellpadding="0" cellspacing="0" style="max-width:520px;background:#ffffff;border-radius:16px;padding:32px">
<tr><td style="font-size:22px;font-weight:800;color:#0e6f84">Atam</td></tr>
<tr><td style="padding-top:18px;font-size:20px;font-weight:700">{escape(title)}</td></tr>
<tr><td style="padding-top:10px;font-size:15px;line-height:1.55;color:#36515a">{intro}</td></tr>
<tr><td style="padding:26px 0"><a href="{escape(link)}" style="display:inline-block;background:#0e7c92;color:#ffffff;text-decoration:none;font-weight:700;padding:13px 22px;border-radius:10px">{escape(button)}</a></td></tr>
<tr><td style="font-size:13px;line-height:1.5;color:#6b8189">{outro}<br><br>Si le bouton ne marche pas, copiez ce lien :<br><span style="word-break:break-all">{escape(link)}</span></td></tr>
</table>
<div style="padding-top:14px;font-size:12px;color:#8aa0a6">Atam · Atlas NéoDig</div>
</td></tr></table></body></html>"""


def send_access(to: str, full_name: str, link: str, reset: bool = False) -> None:
    """The e-mail with the link to choose a password: new account (reset=False) or forgotten password (reset=True)."""
    name = escape(full_name or to.split("@")[0])
    login_url = settings.APP_PUBLIC_URL.rstrip("/") + "/login"
    if reset:
        subject = "Atam — choisissez un nouveau mot de passe"
        title = "Nouveau mot de passe"
        intro = f"Bonjour {name},<br>une demande de nouveau mot de passe a été faite pour votre compte Atam <b>{escape(to)}</b>."
        outro = "Le lien est valable 24 heures et ne sert qu'une fois. Si vous n'avez rien demandé, ignorez cet e-mail."
    else:
        subject = "Votre accès à Atam, la plateforme RH d'Atlas NéoDig"
        title = "Bienvenue sur Atam"
        intro = (f"Bonjour {name},<br>votre compte Atam est prêt. Votre identifiant est votre adresse professionnelle "
                 f"<b>{escape(to)}</b>. Cliquez sur le bouton pour choisir votre mot de passe.")
        outro = f"Le lien est valable 24 heures et ne sert qu'une fois. Ensuite, connectez-vous sur {escape(login_url)}."
    text = f"{title}\n\nBonjour {full_name or to},\nChoisissez votre mot de passe Atam ici (valable 24 h) :\n{link}\n\nConnexion : {login_url}\n"
    send(to, subject, text, _layout(title, intro, "Choisir mon mot de passe", link, outro))
