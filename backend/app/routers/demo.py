"""Demo instance: what the sign-in page shows, and the guard that keeps the demo usable for every visitor.

Only active with DEMO_MODE=true (the demo instance). On the company's own Atam it does nothing.
"""
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.config import settings

router = APIRouter(prefix="/demo", tags=["Demo"])

DEMO_DOMAIN = "demo.atlasneodig.com"
ACCOUNTS = [
    {"role": "hr", "label": "Responsable RH", "email": f"rh@{DEMO_DOMAIN}", "name": "Salma Berrada"},
    {"role": "admin", "label": "Direction", "email": f"direction@{DEMO_DOMAIN}", "name": "Karim El Fassi"},
    {"role": "employee", "label": "Employé", "email": f"employe@{DEMO_DOMAIN}", "name": "Youssef Amrani"},
    {"role": "intern", "label": "Stagiaire", "email": f"stagiaire@{DEMO_DOMAIN}", "name": "Imane Tazi"},
]


@router.get("")
def demo_info():
    """Public: tells the web app it is the demo, with the demo logins to show on the sign-in page."""
    if not settings.DEMO_MODE:
        return {"demo": False}
    return {
        "demo": True,
        "accounts": [{k: a[k] for k in ("role", "label", "email", "name")} for a in ACCOUNTS],
        "password": settings.DEMO_PASSWORD,
        "reset_hour": settings.DEMO_RESET_HOUR,
    }


# ── Guard ─────────────────────────────────────────────────────────────────────
# What one visitor could do to spoil the demo for the next ones, or to send data out of it.
_FROZEN = [
    ("PATCH", r"^/api/users/(?:[^/]+/role|role-by-email)$"),
    ("POST", r"^/api/users/[^/]+/send-access$"),
    ("POST", r"^/api/auth/(?:set-password|forgot-password|register)$"),
    ("*", r"^/api/webhooks(?:/.*)?$"),
    ("POST", r"^/api/integrations/.*$"),
    ("DELETE", r"^/api/integrations/.*$"),
]
_AI = re.compile(r"^/api/(?:copilot|tenders|cv|annonces|entretiens|talents)(?:/|$)|^/api/documents/generate$|^/api/employees/[^/]+/analy")
_ai_calls = {"day": "", "n": 0}


def _demo_error(status: int, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": detail})


async def demo_guard(request: Request, call_next):
    if not settings.DEMO_MODE:
        return await call_next(request)
    path, method = request.url.path, request.method
    for m, rx in _FROZEN:
        if (m == "*" and method != "GET" or m == method) and re.match(rx, path):
            return _demo_error(403, "Action désactivée dans la démo (elle reste disponible dans votre version d'Atam).")
    if method == "POST" and _AI.match(path):
        today = datetime.now(ZoneInfo("Africa/Casablanca")).date().isoformat()
        if _ai_calls["day"] != today:
            _ai_calls.update(day=today, n=0)
        _ai_calls["n"] += 1
        if _ai_calls["n"] > settings.DEMO_AI_DAILY_LIMIT:
            return _demo_error(429, "Le quota IA de la démo est atteint pour aujourd'hui. Il revient demain matin.")
    return await call_next(request)
