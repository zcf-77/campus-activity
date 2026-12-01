from flask import g, redirect, render_template, request, session

from app.common.errors import BusinessError
from . import bp, service


def home(role):
    return "/activities" if role == "student" else "/admin/activities"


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
        return redirect(home(g.user["role"]), 303 if request.method == "POST" else 302)
    if request.method == "GET":
        return render_template("auth/login.html")
    account = request.form.get("account", "").strip()
    if not service.authenticate(account, request.form.get("password", "")):
        error = BusinessError("AUTH02")
        return render_template("auth/login.html", account=account, error=error.message), error.status
    from .repository import profile
    return redirect(home(profile(session["user_id"])["role"]), 303)


@bp.post("/logout")
def logout():
    if request.args or request.form.keys() - {"csrf_token"}:
        raise BusinessError("REQ01")
    session.clear()
    return redirect("/login", 303)
