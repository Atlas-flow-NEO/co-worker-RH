"""Authentication — Supabase Auth of the Atlas NéoDig project proves WHO the user is, Atam decides WHAT they can do.

- login / refresh: Supabase Auth (GoTrue) password and refresh-token grants, called with the public (anon) key
- every request: the access token is checked against Supabase Auth (GET /auth/v1/user), result cached briefly
- the Atam role comes from the rh.user_roles table (managed in Atam's Users page). Unknown users are "employee".
- accounts are never self-created: HR creates them in Utilisateurs, for company addresses only (ALLOWED_EMAIL_DOMAINS).
  Access and password-reset e-mails are sent by Atam itself (mail_service) with links that point straight at Atam.
"""
import hashlib
import secrets
import time

import httpx
from fastapi import HTTPException, status
from loguru import logger
from supabase import Client

from app.config import settings

_TTL = 300  # seconds a validated token stays cached
ATAM_FLAG = "atam"  # app_metadata key set on every account Atam creates (see _identity)
_token_cache: dict[str, tuple[float, dict]] = {}


def _auth_url(path: str) -> str:
    return settings.SUPABASE_URL.rstrip("/") + "/auth/v1" + path


def _public_headers(token: str | None = None) -> dict:
    h = {"apikey": settings.SUPABASE_ANON_KEY, "Content-Type": "application/json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def _key(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _post(path: str, body: dict, token: str | None = None) -> httpx.Response:
    try:
        return httpx.post(_auth_url(path), json=body, headers=_public_headers(token), timeout=20)
    except httpx.HTTPError as e:
        logger.error(f"[AUTH] Supabase Auth unreachable ({path}): {e}")
        raise HTTPException(status_code=503, detail="Service d'authentification indisponible, réessayez.")


def allowed_domains() -> list[str]:
    return [d.strip().lower().lstrip("@") for d in settings.ALLOWED_EMAIL_DOMAINS.split(",") if d.strip()]


def check_email_domain(email: str) -> None:
    """Only company addresses (ALLOWED_EMAIL_DOMAINS, e.g. atlasneodig.com) may have an Atam account."""
    domains = allowed_domains()
    if domains and email.strip().lower().rsplit("@", 1)[-1] not in domains:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Seules les adresses professionnelles @{' / @'.join(domains)} ont accès à Atam.",
        )


def _identity(user: dict) -> dict:
    meta = user.get("user_metadata") or {}
    email = (user.get("email") or "").lower()
    check_email_domain(email)
    # Only accounts created by Atam (HR invitation / creation) carry app_metadata.atam. app_metadata can only be written
    # with the secret key, so an account someone signed up for by themselves with the public key never gets in.
    if not (user.get("app_metadata") or {}).get(ATAM_FLAG):
        logger.warning(f"[AUTH] account not created by Atam refused: {email}")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Ce compte n'a pas accès à Atam. Demandez une invitation à votre service RH.")
    return {"id": user.get("id"), "email": email, "full_name": meta.get("full_name") or ""}


def login(email: str, password: str) -> dict:
    """Password sign-in. Returns {access_token, refresh_token, id, email, full_name}."""
    check_email_domain(email)
    r = _post("/token?grant_type=password", {"email": email.strip().lower(), "password": password})
    if r.status_code in (400, 401):
        # One generic message on screen, so it cannot be used to find out which accounts exist.
        logger.warning(f"[AUTH] login refused: HTTP {r.status_code} · {r.text[:200]} · account {email.strip().lower()}")
        raise HTTPException(status_code=401, detail="Email ou mot de passe incorrect")
    if r.status_code != 200:
        logger.error(f"[AUTH] login unexpected answer: HTTP {r.status_code} · {r.text[:200]}")
        raise HTTPException(status_code=502, detail=f"Réponse inattendue du service d'authentification ({r.status_code})")
    data = r.json()
    identity = _identity(data.get("user") or {})
    _token_cache[_key(data["access_token"])] = (time.time() + _TTL, identity)
    return {"access_token": data["access_token"], "refresh_token": data.get("refresh_token"), **identity}


def refresh(refresh_token: str) -> dict:
    """Renew an access token. Returns {access_token, refresh_token}."""
    r = _post("/token?grant_type=refresh_token", {"refresh_token": refresh_token})
    if r.status_code in (400, 401, 403):
        raise HTTPException(status_code=401, detail="Session expirée, reconnectez-vous")
    if r.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Réponse inattendue du service d'authentification ({r.status_code})")
    data = r.json()
    return {"access_token": data["access_token"], "refresh_token": data.get("refresh_token") or refresh_token}


def verify_token(token: str) -> dict:
    """Validate an access token (cached) and return {id, email, full_name}."""
    k = _key(token)
    hit = _token_cache.get(k)
    if hit and hit[0] > time.time():
        return hit[1]
    try:
        r = httpx.get(_auth_url("/user"), headers=_public_headers(token), timeout=15)
    except httpx.HTTPError as e:
        logger.error(f"[AUTH] verify unreachable: {e}")
        raise HTTPException(status_code=503, detail="Service d'authentification indisponible, réessayez.")
    if r.status_code in (401, 403):
        _token_cache.pop(k, None)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session invalide ou expirée")
    if r.status_code != 200:
        raise HTTPException(status_code=502, detail="Le service d'authentification a renvoyé une erreur")
    identity = _identity(r.json())
    if not identity["id"]:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Impossible d'identifier l'utilisateur")
    _token_cache[k] = (time.time() + _TTL, identity)
    if len(_token_cache) > 500:
        now = time.time()
        for old in [x for x, (exp, _) in _token_cache.items() if exp < now]:
            _token_cache.pop(old, None)
    return identity


def ensure_profile(supabase: Client, identity: dict) -> str:
    """Make sure the signed-in user has a profile row; returns the user id."""
    uid = identity["id"]
    res = supabase.table("profiles").select("user_id").eq("user_id", uid).limit(1).execute()
    if not res.data:
        supabase.table("profiles").upsert(
            {"user_id": uid, "full_name": identity.get("full_name") or identity["email"].split("@")[0], "email": identity["email"]},
            on_conflict="user_id",
        ).execute()
    return uid


def _redirect(path: str) -> str:
    return settings.APP_PUBLIC_URL.rstrip("/") + path


def send_password_reset(supabase: Client, email: str) -> None:
    """E-mail a password-reset link from Atam. Unknown or outside addresses: nothing is sent, same answer (no account probing)."""
    email = email.strip().lower()
    try:
        check_email_domain(email)
    except HTTPException:
        return
    uid = find_user_id(supabase, email)
    if not uid:
        logger.info(f"[AUTH] reset asked for unknown account {email}")
        return
    send_access_email(supabase, email, reset=True)


def verify_link(token_hash: str, link_type: str) -> str:
    """Exchange the token of an invitation / reset link (?token_hash=…&type=…) for a short-lived access token.
    Links built this way point straight at Atam, so they do not depend on Supabase's redirect allow-list."""
    if link_type not in ("invite", "recovery", "magiclink", "signup"):
        raise HTTPException(status_code=400, detail="Lien invalide")
    r = _post("/verify", {"type": link_type, "token_hash": token_hash})
    if r.status_code != 200 or not r.json().get("access_token"):
        logger.warning(f"[AUTH] link refused: HTTP {r.status_code} · {r.text[:200]}")
        raise HTTPException(status_code=401, detail="Lien expiré ou déjà utilisé : demandez un nouveau lien.")
    data = r.json()
    _identity(data.get("user") or {})  # same rules as a sign-in (company address, account created by Atam)
    return data["access_token"]


def invitation_link(supabase: Client, email: str, link_type: str = "recovery") -> str:
    """An Atam link that lets the person choose their password (single use, 24 h). It points straight at Atam
    (/reset-password?token_hash=…), so it needs no redirect allow-list in Supabase."""
    res = supabase.auth.admin.generate_link({"type": link_type, "email": email})
    return f"{_redirect('/reset-password')}?token_hash={res.properties.hashed_token}&type={link_type}"


def send_access_email(supabase: Client, email: str, reset: bool = False) -> None:
    """E-mail the person a link to choose their password (welcome e-mail, or reset when reset=True)."""
    from app.services import mail_service
    email = email.strip().lower()
    check_email_domain(email)
    name = ""
    try:
        p = supabase.table("profiles").select("full_name").ilike("email", email).limit(1).execute().data
        name = (p[0].get("full_name") if p else "") or ""
    except Exception:
        pass
    mail_service.send_access(email, name, invitation_link(supabase, email), reset=reset)


def set_password(token: str, password: str) -> None:
    """Set a new password for the user of a recovery / invitation link (its access token)."""
    try:
        r = httpx.put(_auth_url("/user"), json={"password": password}, headers=_public_headers(token), timeout=20)
    except httpx.HTTPError:
        raise HTTPException(status_code=503, detail="Service d'authentification indisponible, réessayez.")
    if r.status_code in (401, 403):
        raise HTTPException(status_code=401, detail="Lien expiré : demandez un nouveau lien.")
    if r.status_code == 422:
        raise HTTPException(status_code=400, detail="Mot de passe refusé : choisissez-en un plus long ou différent de l'ancien.")
    if r.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Réponse inattendue du service d'authentification ({r.status_code})")
    _token_cache.pop(_key(token), None)


def list_auth_users(supabase: Client) -> list[dict]:
    """Every account of the Supabase project, normalized."""
    users, page = [], 1
    while True:
        batch = supabase.auth.admin.list_users(page=page, per_page=200)
        for u in batch:
            meta = u.user_metadata or {}
            users.append({
                "id": u.id,
                "email": (u.email or "").lower(),
                "full_name": meta.get("full_name") or "",
                "is_active": not getattr(u, "banned_until", None),
                "confirmed": bool(getattr(u, "email_confirmed_at", None)),
            })
        if len(batch) < 200:
            return users
        page += 1


def find_user_id(supabase: Client, email: str) -> str | None:
    email = email.strip().lower()
    res = supabase.table("profiles").select("user_id").ilike("email", email).limit(1).execute()
    if res.data:
        return res.data[0]["user_id"]
    for u in list_auth_users(supabase):
        if u["email"] == email:
            return u["id"]
    return None


def invite_user(supabase: Client, email: str, full_name: str = "") -> str:
    """Create the account and e-mail the person a link to choose their own password. Returns the user id."""
    email = email.strip().lower()
    check_email_domain(email)
    name = full_name or email.split("@")[0]
    try:
        res = supabase.auth.admin.create_user({
            "email": email,
            "password": secrets.token_urlsafe(32),  # replaced by the person from the e-mailed link
            "email_confirm": True,
            "user_metadata": {"full_name": name},
            "app_metadata": {ATAM_FLAG: True},
        })
        uid = res.user.id
    except Exception as e:
        logger.error(f"[AUTH] account creation failed for {email}: {e}")
        raise HTTPException(status_code=502, detail=f"Création du compte impossible : {e}")
    supabase.table("profiles").upsert({"user_id": uid, "full_name": name, "email": email}, on_conflict="user_id").execute()
    send_access_email(supabase, email)
    return uid
