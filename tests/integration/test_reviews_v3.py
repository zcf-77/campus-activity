from app.db import get_db
from tests.support import client, post, payload


def test_permission_supplement_and_approve(app):
    reviewer = client(app, "D0", "M1")
    owner = client(app, user="M2")
    with app.app_context():
        get_db().execute("INSERT INTO grants(user_id,capability,valid_from) VALUES(1,'system','2026-01-01')")
    request = {"capability":"college","scope":"法学院","reason":"办理入学"}
    tid = payload(post(owner, "/api/me/tickets", request))["id"]
    assert reviewer.get("/admin/reviews").status_code == owner.get("/me/tickets").status_code == 200
    path = f"/api/admin/reviews/{tid}/decision"
    payload(post(reviewer,path,dict(action="supplement",version=1,comment="补充说明")))
    payload(post(owner,f"/api/me/tickets/{tid}/supplement",dict(version=2,reason="新生档案")))
    payload(post(reviewer,path,dict(action="approve",version=3)))
    with app.app_context():
        assert get_db().execute("SELECT scope FROM grants WHERE user_id=2 AND capability='college'").fetchone()[0]=="法学院"
