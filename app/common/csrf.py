import secrets

from flask import request, session

from .errors import BusinessError


def token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def validate():
    actual = (request.headers.get("X-CSRF-Token") if request.is_json or "X-CSRF-Token" in request.headers
              else request.form.get("csrf_token"))
    expected = session.get("csrf_token")
    if not actual or not expected or not secrets.compare_digest(actual.encode(), expected.encode()):
        raise BusinessError("AUTH04")
