from flask import Blueprint

bp = Blueprint("auth", __name__)

from flask import g, redirect, request, session

from app.common.clock import now
from app.common.errors import BusinessError
from .repository import profile


def load_user():
    g.user = None
    if "user_id" not in session:
        return
    user = profile(session["user_id"])
    if (not user or not user["enabled"] or session.get("session_version") != user["session_version"]
            or (user["must_change"] and (not user["temp_claimed"] or now() >= user["temp_expires_at"]))):
        session.clear()
        return
    if not devices.valid(user["id"]):
        session.clear()
        return
    if user["dual"] and not user["must_change"]:
        if session.get("role") not in ("student","admin") and request.endpoint not in {"auth.choose","auth.switch","auth.logout"}:
            if request.path.startswith("/api/"):
                raise BusinessError("AUTH03")
            return redirect("/choose",303)
        user["role"]=session.get("role",user["role"])
        if user["role"]=="student":
            user["grants"]=set()
        else:
            from app.accounts.policy import active
            user["grants"]={r[0] for r in active(user["id"])}
    if user["must_change"] and request.endpoint not in {"auth.login", "auth.logout", "auth.password"}:
        if request.path.startswith("/api/"):
            raise BusinessError("AUTH05")
        return redirect("/login", 303)
    g.user = user


from . import devices,routes  # noqa: E402, F401
