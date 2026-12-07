from uuid import uuid4

from app.db import get_db
from tests.support import TOKEN, client, payload, scalar

ROOT = "/api/admin/notices"
DATA = {"kind": "activity", "title": "现场安排", "body": "请提前到场", "activity_id": 26, "scope": "all"}


def send(c, data, path=ROOT, key=None):
    return c.post(path, json=data, headers={"X-CSRF-Token": TOKEN, "Idempotency-Key": key or uuid4().hex})


def test_notice_recheck_and_replay(app):
    c = client(app, "D1", "M1")
    assert c.get("/admin/notices?activity_id=26&compose=1").status_code == 200
    payload(send(c, {**DATA, "scope": "present"}, ROOT+"/preview"), 409, "MSG02")
    preview = payload(send(c, DATA, ROOT+"/preview"))
    assert preview["count"] == 18
    with app.app_context():
        get_db().execute("UPDATE registrations SET student_id=3 WHERE student_id=4")
    payload(send(c, {**DATA, "preview_token": preview["preview_token"]}), 409, "REV02")
    assert scalar(app, "SELECT count(*) FROM notifications") == 0
    check = payload(send(c, DATA, ROOT+"/preview"))
    body = {**DATA, "preview_token": check["preview_token"]}
    r = payload(send(c, body, key="notice-one"), 201)
    assert payload(send(c, body, key="notice-one"))["notice_id"] == r["notice_id"]
    assert scalar(app, "SELECT count(*) FROM recipients") == 18
    assert client(app, user="M2").get(ROOT+"/"+str(r["notice_id"])).status_code == 404
    assert "现场安排" in c.get("/admin/notices").text


def test_campus_excludes_disabled_and_requires_grant(app):
    c = client(app, "D0", "M1")
    data = {"kind": "campus", "title": "校园公告", "body": "报名开启"}
    payload(send(c, data, ROOT+"/preview"), 403, "AUTH03")
    with app.app_context():
        db = get_db()
        db.execute("INSERT INTO admin_grants VALUES (1,'campus_publish','2026-12-01 00:00:00')")
        db.execute("UPDATE users SET enabled=0 WHERE id=34")
    check = payload(send(c, data, ROOT+"/preview"))
    assert check["count"] == 31
    payload(send(c, {**data, "preview_token": check["preview_token"]}), 201)
    assert not scalar(app, "SELECT count(*) FROM recipients WHERE user_id=34")
