import json

from flask import g
from app.common import clock, v2
from app.common.access import require
from app.common.responses import ok
from app.common.errors import BusinessError
from app.db import get_db, transaction
from . import bp, repository, service


@bp.post("/api/admin/activities/drafts")
@require("admin")
def autosave():
    data = v2.payload()
    if data.get("action") != "save":
        raise BusinessError("REQ01")
    aid = service.save(g.user["id"], None, data)
    return ok({"activity_id": aid, "version": repository.owned(get_db(), aid, g.user["id"])["version"]})


@bp.patch("/api/admin/activities/<int:id>/revision")
@require("admin")
def revision(id):
    uid = g.user["id"]
    form = v2.payload()
    if form.get("action") == "save":
        service.save(uid, id, form)
        return ok({"activity_id": id, "version": repository.owned(get_db(), id, uid)["version"]})
    revision = form.pop("revision", 0)
    if form.keys() - {*service.FIELDS, *service.META} or form.get("action") != "update":
        raise BusinessError("REQ01")
    if not all(isinstance(value, str) for value in form.values()):
        raise BusinessError("REQ01")
    with transaction() as db:
        def store():
            current = service.editable(db, uid, id)
            if current["status"] != "published":
                raise BusinessError("ACT11")
            service._check_version(form, current)
            version = db.execute("""SELECT version FROM revisions
                WHERE activity_id=? AND editor_id=? AND base_version=?""", (id, uid, current["version"])).fetchone()
            if str(version[0] if version else 0) != str(revision):
                raise BusinessError("REV01")
            draft = {k: v for k, v in form.items() if k in service.FIELDS or k in ("schedule_mode", "wait_enabled", "scopes")}
            service.mode_of(draft.get("schedule_mode", "{}"))
            db.execute("""INSERT OR REPLACE INTO revisions VALUES(?,?,?,?,?,?)""",
                       (id, uid, current["version"], json.dumps(draft), clock.now(), int(revision)+1))
            return {"version": int(revision)+1}
        return ok(v2.once(db, "revision", {**form, "revision": revision}, store))
