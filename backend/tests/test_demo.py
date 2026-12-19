"""Demo mode: off on the company's Atam; on the demo, blocked actions, AI quota, no e-mails, and the seed refuses the real DB."""
import os
import sys
import subprocess
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import demo  # noqa: E402

client = TestClient(app)


def test_off_by_default():
    assert settings.DEMO_MODE is False
    assert client.get("/api/demo").json() == {"demo": False}
    # the guard lets everything through: the route answers itself (401 without a token, not the demo's 403)
    r = client.patch("/api/users/x/role", json={"role": "admin"})
    assert "démo" not in r.text


def test_demo_info_and_frozen_actions():
    with mock.patch.object(settings, "DEMO_MODE", True), mock.patch.object(settings, "DEMO_PASSWORD", "Demo-2026"):
        info = client.get("/api/demo").json()
        assert info["demo"] is True and info["password"] == "Demo-2026"
        assert {a["role"] for a in info["accounts"]} == {"hr", "admin", "employee", "intern"}
        for method, path in [("patch", "/api/users/abc/role"), ("post", "/api/users/abc/send-access"),
                             ("post", "/api/auth/set-password"), ("post", "/api/auth/forgot-password"),
                             ("post", "/api/webhooks"), ("delete", "/api/webhooks/1"), ("post", "/api/integrations/ical")]:
            r = client.request(method.upper(), path, json={})
            assert r.status_code == 403 and "démo" in r.json()["detail"], (method, path, r.status_code)
        # reading and normal work are not blocked by the guard (they reach the route: 401 without a token)
        assert client.get("/api/webhooks").status_code != 403
        assert client.post("/api/leaves", json={}).status_code != 403


def test_ai_daily_quota():
    with mock.patch.object(settings, "DEMO_MODE", True), mock.patch.object(settings, "DEMO_AI_DAILY_LIMIT", 2):
        demo._ai_calls.update(day="", n=0)
        codes = [client.post("/api/copilot/ask", json={}).status_code for _ in range(3)]
        assert codes[0] != 429 and codes[1] != 429 and codes[2] == 429, codes
        demo._ai_calls.update(day="", n=0)


def test_no_email_in_demo():
    from app.services import mail_service
    with mock.patch.object(settings, "DEMO_MODE", True), mock.patch("smtplib.SMTP") as smtp, mock.patch("smtplib.SMTP_SSL") as ssl_:
        mail_service.send("x@demo.atlasneodig.com", "Test", "t", "<p>t</p>")
        assert not smtp.called and not ssl_.called


def test_seed_refuses_real_database():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "DEMO_MODE": "true", "DEMO_PASSWORD": "x",
           "DEMO_DATABASE_URL": "postgresql://postgres.xamnicdqawhxpojoyfab:pw@host:5432/postgres"}
    r = subprocess.run([sys.executable, "scripts/demo_seed.py", "--yes"], cwd=here, env=env, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode != 0 and "réelle" in (r.stderr + r.stdout), r.stderr[-300:]
    env.pop("DEMO_MODE")
    env["DEMO_MODE"] = "false"
    r = subprocess.run([sys.executable, "scripts/demo_seed.py", "--yes"], cwd=here, env=env, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode != 0 and "DEMO_MODE" in (r.stderr + r.stdout)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
