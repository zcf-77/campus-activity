from functools import wraps

from flask import g, redirect, request, url_for

from .errors import BusinessError


def login_required():
    if request.path.startswith("/api/"):
        raise BusinessError("AUTH01")
    return redirect(url_for("auth.login"), 303 if request.method == "POST" else 302)


def require(role, permission=None):
    def decorate(fn):
        @wraps(fn)
        def checked(*args, **kwargs):
            if not g.user:
                return login_required()
            if g.user["role"] != role or (permission and permission not in g.user["grants"]):
                raise BusinessError("AUTH03")
            return fn(*args, **kwargs)
        return checked
    return decorate
