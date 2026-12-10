from flask import current_app, g, render_template, request, send_from_directory

from app.common.errors import BusinessError
from app.common.responses import ok
from app.common.v2 import payload, save_image
from . import bp, repository, service


from app.accounts.enroll import directory
from app.db import transaction,get_db

PREFERENCES={"student":{"events":"活动推荐","deadline":"报名截止","start":"活动开始","checkin":"签到提醒","credit":"积分到账提醒"},
             "admin":{"full":"活动满员","start":"签到开放","review":"待审核事项","settle":"待结算"}}


@bp.patch("/api/me/preferences")
def preferences():
    data=payload()
    if not data or data.keys()-PREFERENCES[g.user["role"]].keys() or not all(type(v) is bool for v in data.values()):
        raise BusinessError("REQ01")
    with transaction() as db:
        db.executemany("INSERT OR REPLACE INTO preferences(user_id,channel,enabled) VALUES(?,?,?)",
                       [(g.user["id"],k,v) for k,v in data.items()])
    return ok(data)


@bp.get("/admin/profile")
@bp.get("/me/profile")
def page():
    if request.path.startswith("/admin/") and g.user["role"]!="admin":
        raise BusinessError("AUTH03")
    prefs=dict(get_db().execute("SELECT channel,enabled FROM preferences WHERE user_id=?",(g.user["id"],)))
    counts, logs = repository.overview(g.user)
    return render_template("profile/page.html", person=repository.personal_data(g.user["id"]),
                           counts=counts, logs=logs, units=directory(),prefs=prefs,options=PREFERENCES[g.user['role']])


@bp.patch("/api/me/profile")
def profile():
    return ok(service.update(payload()))


@bp.route("/api/me/avatar", methods=["GET", "POST", "DELETE"])
def avatar():
    if request.method == "GET":
        if not g.user["avatar_key"]:
            raise BusinessError("RES01")
        return send_from_directory(current_app.config["MEDIA_ROOT"], g.user["avatar_key"])
    if request.method == "DELETE":
        data = payload()
        if set(data) != {"version"}:
            raise BusinessError("REQ01")
        return ok(service.update({"version": data["version"], "avatar_key": None}, image=True))
    if (set(request.files) != {"file"} or len(request.files.getlist("file")) != 1
            or request.form.keys() - {"version", "csrf_token", "request_key"}):
        raise BusinessError("REQ01")
    version = request.form.get("version", type=int)
    if version != g.user["version"]:
        raise BusinessError("REV01")
    key = save_image(request.files["file"], avatar=True)
    try:
        return ok(service.update({"version": version, "avatar_key": key}, image=True))
    except Exception:
        (current_app.config["MEDIA_ROOT"] / key).unlink(missing_ok=True)
        raise
