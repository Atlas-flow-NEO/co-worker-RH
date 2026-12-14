"""Sign-in through Supabase Auth: generic errors for the browser, no password in the logs, and only accounts created by
Atam (app_metadata.atam) get in:  python backend/tests/test_auth_login.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import httpx  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from loguru import logger  # noqa: E402

from app.services import auth_service  # noqa: E402

SECRET = "S3cret-pass-123"
REQ = httpx.Request("POST", "https://x.supabase.co/auth/v1/token")


def session(app_metadata):
    return httpx.Response(200, request=REQ, json={
        "access_token": "tok-" + str(app_metadata), "refresh_token": "ref",
        "user": {"id": "u1", "email": "Contact@AtlasNeoDig.com", "user_metadata": {"full_name": "Contact"}, "app_metadata": app_metadata},
    })


def attempt(answer):
    """Run auth_service.login against a fake Supabase Auth answer; returns (result or exception, captured log text)."""
    logs: list = []
    sink = logger.add(lambda m: logs.append(str(m)), level="DEBUG")
    real = auth_service.httpx.post
    auth_service.httpx.post = lambda url, json=None, headers=None, timeout=None: answer  # noqa: A002
    try:
        out = auth_service.login("contact@atlasneodig.com", SECRET)
    except HTTPException as e:
        out = e
    finally:
        auth_service.httpx.post = real
        logger.remove(sink)
    return out, "".join(logs)


def test_wrong_password_is_generic_and_never_logs_the_password():
    out, logs = attempt(httpx.Response(400, request=REQ, json={"error": "invalid_grant", "error_description": "Invalid login credentials"}))
    assert isinstance(out, HTTPException) and out.status_code == 401
    assert out.detail == "Email ou mot de passe incorrect"
    assert "Invalid login credentials" in logs and SECRET not in logs


def test_account_created_by_atam_signs_in():
    out, _ = attempt(session({"provider": "email", "atam": True}))
    assert not isinstance(out, HTTPException), out
    assert out["id"] == "u1" and out["email"] == "contact@atlasneodig.com" and out["access_token"]


def test_self_signed_up_account_is_refused():
    # someone used the public key to sign up by themselves: no app_metadata.atam
    out, _ = attempt(session({"provider": "email"}))
    assert isinstance(out, HTTPException) and out.status_code == 403


def test_outside_address_is_refused_before_asking_supabase():
    called = []
    real = auth_service.httpx.post
    auth_service.httpx.post = lambda *a, **k: called.append(1)
    try:
        auth_service.login("someone@gmail.com", SECRET)
        raise AssertionError("no error")
    except HTTPException as e:
        assert e.status_code == 403 and "atlasneodig.com" in e.detail
    finally:
        auth_service.httpx.post = real
    assert not called


def test_outside_address_session_is_refused():
    # an account with another domain (created before the rule, or by hand in Supabase) cannot use its session either
    try:
        auth_service._identity({"id": "u2", "email": "x@gmail.com", "app_metadata": {"atam": True}})
        raise AssertionError("no error")
    except HTTPException as e:
        assert e.status_code == 403


def test_auth_service_down_is_a_503():
    def boom(*a, **k):
        raise httpx.ConnectError("down")
    real = auth_service.httpx.post
    auth_service.httpx.post = boom
    try:
        auth_service.login("a@atlasneodig.com", SECRET)
        raise AssertionError("no error")
    except HTTPException as e:
        assert e.status_code == 503
    finally:
        auth_service.httpx.post = real


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print("PASS", name)
            except Exception as e:  # noqa: BLE001
                import traceback; traceback.print_exc(); fails += 1; print("FAIL", name, type(e).__name__, e)
    print(f"{fails} failed" if fails else "all passed")
    sys.exit(1 if fails else 0)
