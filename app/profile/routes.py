from flask import current_app, g, render_template, request, send_from_directory

from app.common.errors import BusinessError
from app.common.responses import ok
from app.common.v2 import payload, save_image
from . import bp, repository, service


@bp.get("/me/profile")
def page():
    counts, logs = repository.overview(g.user)
    return render_template("profile/page.html", person=repository.personal_data(g.user["id"]),
                           counts=counts, logs=logs)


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
