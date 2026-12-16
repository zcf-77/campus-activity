from flask import g, redirect, render_template, request, session

from app.common.errors import BusinessError
from . import bp, service
from app.common.responses import ok


def home(role):
    return "/home" if role == "student" else "/admin"


@bp.get("/")
def index():
    if request.args:
        raise BusinessError("REQ01")
    return redirect(home(g.user["role"]) if g.user else "/login")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.args or request.form.keys() - {"account", "password", "csrf_token"}:
        raise BusinessError("REQ01")
    if g.user:
        if g.user["must_change"]:
            return render_template("auth/login.html", force=True, user=None)
        return redirect(home(g.user["role"]), 303 if request.method == "POST" else 302)
    if request.method == "GET":
        return render_template("auth/login.html")
    account = request.form.get("account", "").strip()
    try:
        user = service.authenticate(account, request.form.get("password", ""))
    except BusinessError as error:
        return render_template("auth/login.html", account=account, error=error.message,
                               retry_in=error.errors.get("retry_in",0)), error.status
    return redirect("/login" if user["must_change"] else ("/choose" if user["dual"] else home(user["role"])), 303)


@bp.post("/api/me/password")
def password():
    if request.args:
        raise BusinessError("REQ01")
    service.change_password(request.get_json())
    return ok({"login_required": True})


@bp.post("/logout")
def logout():
    if request.args or request.form.keys() - {"csrf_token"}:
        raise BusinessError("REQ01")
    from app.db import get_db
    from app.common.clock import now
    if session.get("device_id"):
        get_db().execute("UPDATE sessions SET revoked_at=? WHERE id=?", (now(),session["device_id"]))
    session.clear()
    return redirect("/login", 303)


@bp.post("/api/auth/login")
def login_json():
    data=request.get_json()
    if not isinstance(data.get("identifier"),str) or not isinstance(data.get("password"),str):
        raise BusinessError("REQ01")
    user=service.authenticate(data["identifier"].strip(),data["password"])
    return ok({"next":"/login" if user["must_change"] else "/choose" if user["dual"] else home(user["role"])})


def select_role(role):
    if not g.user["dual"] or role not in ("admin","student"):
        raise BusinessError("AUTH03")
    session["role"]=role
    session.pop("csrf_token",None)
    return home(role)


@bp.route("/choose",methods=["GET","POST"])
def choose():
    if not g.user["dual"]:
        raise BusinessError("AUTH03")
    if request.method=="POST":
        return redirect(select_role(request.form.get("role")),303)
    return render_template("auth/choose.html",user=None)


@bp.post("/api/auth/switch")
def switch():
    return ok({"next":select_role(request.get_json().get("role"))})
