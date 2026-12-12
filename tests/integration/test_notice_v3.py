from tests.support import client, payload, post
from tests.integration.test_notices_v2 import DATA, ROOT


def test_publicity(app):
    c = client(app, "D1", "M1")
    target = dict(DATA, scope="promo")
    state = payload(post(c, ROOT+"/preview", target))
    assert state["count"] == 14
    result = payload(post(c, ROOT, dict(target, preview_token=state["preview_token"])), 201)
    assert result["count"] == 14
    assert payload(post(c, ROOT+"/audience", dict(DATA, scope="present")))["count"] == 0



def test_plan_and_reminder(app):
    from tests.conftest import set_clock
    from app.notices.plans import scan
    from app.db import get_db
    c = client(app, "D1", "M1")
    draft = payload(post(c, ROOT+"/drafts",DATA))
    target = dict(DATA,draft_id=draft["plan_id"],planned_at="2026-12-26T11:00",pinned=True)
    preview = payload(post(c, ROOT+"/preview",target))
    plan = payload(post(c, ROOT,dict(target,preview_token=preview["preview_token"])))
    assert plan["status"]=="scheduled"
    assert c.get("/admin/notices").status_code==200
    set_clock(app,"26 11:00:00")
    with app.app_context():
        scan()
        scan()
        nid = get_db().execute("SELECT notice_id FROM dispatch_plans WHERE state='sent'").fetchone()[0]
    url = ROOT+f"/{nid}"
    assert len(payload(c.get(url))["members"])==18
    assert payload(post(c,url+"/remind"))["count"]==18
    payload(post(c,url+"/remind"),409,"MSG03")
    payload(post(c,url+"/withdraw"))
    payload(post(c,url+"/remind"),409,"MSG03")
