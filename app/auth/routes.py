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
        return render_template("auth/login.html", account=account, error=error.message), error.status
    return redirect("/login" if user["must_change"] else home(user["role"]), 303)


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
    session.clear()
    return redirect("/login", 303)
