"""Auth router — /api/auth (Supabase Auth of the Atlas NéoDig project)"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from supabase import Client

from app.database import get_db
from app.dependencies import get_current_user
from app.schemas import LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.repositories import auth_repository
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])

@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, supabase: Client = Depends(get_db)):
    """Authenticate with Supabase Auth; the Atam role is read from user_roles (managed in Atam)."""
    t = auth_service.login(payload.email, payload.password)

    try:
        user_id = auth_service.ensure_profile(supabase, t)
        raw_role = "employee"
        role_res = auth_repository.get_user_role(supabase, user_id)
        if role_res is not None and role_res.data:
            raw_role = role_res.data.get("role", "employee")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Impossible de vérifier votre rôle: {e}")

    role_name = "hr" if raw_role == "rh" else raw_role
    return {
        "access_token": t["access_token"],
        "token_type": "bearer",
        "user_id": user_id,
        "email": t["email"],
        "role": role_name,
        "role_name": role_name,
        "refresh_token": t.get("refresh_token"),
    }


class RefreshRequest(BaseModel):
    refresh_token: str


@router.post("/refresh")
def refresh_session(payload: RefreshRequest):
    """Renew the access token without asking for the password again."""
    return auth_service.refresh(payload.refresh_token)


class ForgotPasswordRequest(BaseModel):
    email: str


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, supabase: Client = Depends(get_db)):
    """E-mail a password-reset link. Same answer whether the account exists or not."""
    auth_service.send_password_reset(supabase, payload.email)
    return {"ok": True}


class SetPasswordRequest(BaseModel):
    password: str
    # link sent by Supabase (#access_token=…) or built by Atam (?token_hash=…&type=…)
    access_token: str | None = None
    token_hash: str | None = None
    type: str | None = None


@router.post("/set-password")
def set_password(payload: SetPasswordRequest):
    """Choose a password from an invitation or reset link."""
    if len(payload.password) < 8:
        raise HTTPException(status_code=400, detail="Le mot de passe doit contenir au moins 8 caractères.")
    token = payload.access_token
    if not token:
        if not (payload.token_hash and payload.type):
            raise HTTPException(status_code=400, detail="Lien invalide")
        token = auth_service.verify_link(payload.token_hash, payload.type)
    auth_service.set_password(token, payload.password)
    return {"ok": True}


@router.post("/register", response_model=UserOut)
def register(payload: RegisterRequest):
    """No self sign-up: accounts are created by HR (invitation e-mail) in Utilisateurs."""
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Les comptes sont créés par votre service RH : demandez une invitation.",
    )


@router.get("/me", response_model=UserOut)
def get_me(current_user: dict = Depends(get_current_user)):
    return current_user
