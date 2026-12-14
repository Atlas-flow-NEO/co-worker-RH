"""Users & account management — /api/users"""
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from supabase import Client

from app.database import get_db
from app.dependencies import require_hr_or_admin
from app.repositories import user_repository

router = APIRouter(prefix="/users", tags=["User Management"])

# Valid DB enum values: 'rh' (→ displayed as HR Admin) and 'admin'
# Employee users have NO entry in user_roles (backend defaults to 'employee')

def _to_db_role(role: str) -> str | None:
    """Normalize frontend role string to DB enum value, or None for employee."""
    r = role.strip().lower()
    if r in ("hr", "hr_admin", "admin_rh", "rh"):
        return "rh"
    if r == "admin":
        return "admin"
    return None  # employee — no user_roles entry


def _to_display_role(db_role: str | None) -> str:
    if db_role == "rh":
        return "hr"
    if db_role == "admin":
        return "admin"
    return "employee"


class UserRoleUpdate(BaseModel):
    role: str


# ── List platform users (accounts of the Supabase Auth project) ───────────────

@router.get("")
async def list_users(
    db: Client = Depends(get_db),
    current_user: dict = Depends(require_hr_or_admin),
):
    from app.services import auth_service
    try:
        roles_res = user_repository.list_user_roles(db)
        roles = {r["user_id"]: r for r in (roles_res.data or [])}
        profiles = {p["user_id"]: p for p in (user_repository.list_profiles_summary(db).data or []) if p.get("user_id")}
        accounts = auth_service.list_auth_users(db)
    except Exception as e:
        return {"data": [], "count": 0, "error": str(e)}

    out = []
    for u in accounts:
        p = profiles.get(u["id"]) or {}
        out.append({
            "user_id": u["id"],
            "email": u["email"],
            "full_name": p.get("full_name") or u["full_name"] or u["email"].split("@")[0],
            "role": _to_display_role(roles.get(u["id"], {}).get("role")),
            "source": "atam",
            "is_active": u["is_active"],
            # invited but has not chosen a password yet
            "pending": not u["confirmed"],
            "created_at": p.get("created_at"),
        })
    out.sort(key=lambda r: (r["role"] == "employee", (r["full_name"] or "").lower()))
    return {"data": out, "count": len(out)}


# ── Update user role ───────────────────────────────────────────────────────────

def _apply_role(db: Client, user_id: str, body_role: str, current_user: dict) -> dict:
    db_role = _to_db_role(body_role)

    # Never let an HR/admin demote themselves, nor remove the last privileged account:
    # that is how an HR admin ends up locked out as a plain "employee".
    if db_role is None:
        if user_id == current_user.get("id"):
            raise HTTPException(status_code=400, detail="Vous ne pouvez pas retirer votre propre accès RH")
        try:
            if user_repository.count_privileged_roles(db) <= 1:
                raise HTTPException(status_code=400, detail="Impossible de retirer le dernier compte RH/admin")
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=503, detail=f"Vérification des rôles impossible: {e}")

    try:
        if db_role:
            # Upsert (no delete first): a failed insert can no longer leave the user role-less
            user_repository.upsert_user_role(db, user_id, db_role)
            return {"user_id": user_id, "role": _to_display_role(db_role)}
        # Employee — no entry needed
        user_repository.delete_user_role(db, user_id)
        return {"user_id": user_id, "role": "employee"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


class RoleByEmail(BaseModel):
    email: str
    role: str
    full_name: str = ""


@router.patch("/role-by-email")
async def update_role_by_email(
    body: RoleByEmail,
    db: Client = Depends(get_db),
    current_user: dict = Depends(require_hr_or_admin),
):
    """Set the Atam role of a person identified by e-mail. Unknown address: the account is created and an
    invitation e-mail is sent (the person chooses their own password from the link)."""
    from app.services import auth_service
    email = body.email.strip().lower()
    if "@" not in email:
        raise HTTPException(status_code=400, detail="Adresse e-mail invalide")
    user_id = auth_service.find_user_id(db, email) or auth_service.invite_user(db, email, body.full_name)
    return _apply_role(db, user_id, body.role, current_user)


@router.patch("/{user_id}/role")
async def update_user_role(
    user_id: str,
    body: UserRoleUpdate,
    db: Client = Depends(get_db),
    current_user: dict = Depends(require_hr_or_admin),
):
    return _apply_role(db, user_id, body.role, current_user)


# ── Create user account (HR or Employee) ──────────────────────────────────────

@router.post("/create-employee", status_code=201)
async def create_user_account(
    payload: dict,
    db: Client = Depends(get_db),
    current_user: dict = Depends(require_hr_or_admin),
):
    email     = (payload.get("email") or "").strip()
    password  = payload.get("password") or ""
    full_name = (payload.get("full_name") or email.split("@")[0]).strip()
    role_raw  = payload.get("role", "employee")

    if not email:
        raise HTTPException(status_code=400, detail="Email requis")
    from app.services import auth_service
    auth_service.check_email_domain(email)
    # No password: the person chooses it from the access e-mail (recommended). A password set by HR stays possible.
    if password and len(password) < 6:
        raise HTTPException(status_code=400, detail="Mot de passe minimum 6 caractères")
    if not password:
        import secrets
        password = secrets.token_urlsafe(32)

    db_role = _to_db_role(role_raw)

    # Create Supabase auth user (auto-confirmed)
    try:
        user_res = user_repository.create_auth_user(db, email, password, full_name)
        user_id = user_res.user.id
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Erreur création compte: {str(e)}")

    # Assign role in user_roles (HR Admin only; employees have no entry)
    if db_role:
        try:
            user_repository.delete_user_role(db, user_id)
            user_repository.create_user_role(db, user_id, db_role)
        except Exception:
            pass

    # Create profile
    try:
        user_repository.delete_profile(db, user_id)
        user_repository.create_profile(db, user_id, full_name, email)
    except Exception:
        pass

    # Link to existing employee record so portal email-lookup works
    employee_id = payload.get("employee_id")
    if employee_id:
        try:
            user_repository.link_employee_email(db, employee_id, email)
        except Exception:
            pass

    # Access e-mail with a link to choose the password. The account exists even if the e-mail fails: HR can resend it.
    email_error = None
    try:
        auth_service.send_access_email(db, email)
    except HTTPException as e:
        email_error = e.detail

    return {
        "id":          user_id,
        "email":       email,
        "full_name":   full_name,
        "role":        _to_display_role(db_role),
        "email_sent":  email_error is None,
        "email_error": email_error,
    }


@router.post("/{user_id}/send-access")
async def send_access(
    user_id: str,
    db: Client = Depends(get_db),
    current_user: dict = Depends(require_hr_or_admin),
):
    """(Re)send the e-mail with a link to choose a password (new link, valid 24 h)."""
    from app.services import auth_service
    try:
        u = db.auth.admin.get_user_by_id(user_id).user
    except Exception:
        raise HTTPException(status_code=404, detail="Compte introuvable")
    auth_service.send_access_email(db, u.email)
    return {"ok": True, "email": u.email}


# ── List document requests (HR manages) ────────────────────────────────────────

@router.get("/document-requests")
async def list_doc_requests(
    status: str = "",
    db: Client = Depends(get_db),
    current_user: dict = Depends(require_hr_or_admin),
):
    try:
        return user_repository.list_document_requests(db, status).data or []
    except Exception:
        return []


@router.patch("/document-requests/{req_id}")
async def update_doc_request(
    req_id: str,
    payload: dict,
    db: Client = Depends(get_db),
    current_user: dict = Depends(require_hr_or_admin),
):
    payload.pop("id", None)
    payload["updated_at"] = datetime.utcnow().isoformat()
    try:
        res = user_repository.update_document_request(db, req_id, payload)
        return (res.data or [{}])[0]
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
