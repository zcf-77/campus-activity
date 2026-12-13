from uuid import uuid4

from app.db import transaction
from app.settings import current
from tests.support import client, payload, page, post, scalar, TOKEN


def admin(app):
    c = client(app, "D1", "M1")
    with app.app_context(), transaction() as db:
        db.execute("""INSERT INTO grants(user_id,capability,valid_from)
                      VALUES(1,'system','2026-12-01 00:00:00')""")
        db.execute("""INSERT INTO audit_logs(actor_id,action,target_type,target_id,outcome,summary,created_at)
                      VALUES(1,'update','activity','26','success','secret-value','2026-12-25 10:00:00')""")
    return c


def settings(c, data):
    return c.patch("/api/admin/settings", json=data, headers={
        "X-CSRF-Token": TOKEN, "Idempotency-Key": uuid4().hex})


def test_settings_and_audit(app):
    c = admin(app)
    other = client(app, user="M2")
    with app.app_context(), transaction() as db:
        version = current(db)["version"]
    data = dict(term_start="2026-12-26", term_end="2027-01-31", demo=False, version=version)
    payload(settings(other, data), 403, "AUTH03")
    payload(other.get("/api/admin/audit"), 403, "AUTH03")
    payload(settings(c, dict(data, term_end=data["term_start"])), 422, "REQ04")
    assert payload(settings(c, data))["version"] == version+1
    payload(settings(c, data), 409, "REV01")
    assert scalar(app, "SELECT term_start FROM system_settings") == "2026-12-26"
    assert "演示收件箱" in page(c, "/admin/settings?tab=settings")
    assert "修改活动" in page(c, "/admin/settings?q=activity")
    result = payload(c.get("/api/admin/audit?q=activity&date=2026-12-25"))
    assert result["records"][0]["actor_id"] == 1
    assert "secret-value" not in str(result)


def test_retry_only_failed(app, monkeypatch):
    c = admin(app)
    with app.app_context(), transaction() as db:
        db.execute("""INSERT OR REPLACE INTO jobs(event_key,target_type,target_id,run_at,state,attempts)
                      VALUES('reminder-scan','scheduler','scan','2026-12-26 10:00:00','failed',4)""")
    number = scalar(app, "SELECT id FROM jobs WHERE event_key='reminder-scan'")
    path = f"/api/admin/jobs/{number}/retry"
    assert "重试任务" in page(c, "/admin/settings?tab=jobs")
    calls = []
    monkeypatch.setattr("app.inbox.reminders.scan", lambda: calls.append(1))
    payload(post(client(app, user="M2"), path), 403, "AUTH03")
    payload(post(c, path))
    payload(post(c, path), 409, "REV01")
    assert calls == [1]
    assert scalar(app, "SELECT state FROM jobs WHERE event_key='reminder-scan'") == "done"
