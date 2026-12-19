"""临时系统管理员的在途工单交接。"""
import pytest

from app.accounts.reviews import deadlines
from app.db import transaction
from tests.acceptance.account_checks import add_grant, guest, profile
from tests.conftest import set_clock
from tests.support import TOKEN, client, payload, post, scalar


def reviewers(app):
    admin = client(app, "D0", "M1")
    add_grant(app, "system")
    grant = payload(post(admin, "/api/admin/grants", dict(
        user_id=2, capability="system", valid_to="2026-12-24 08:05:00")))
    return admin, client(app, user="M2"), grant["id"]


def recovery(app):
    applicant = guest(app)
    req = payload(post(applicant, "/api/recovery/tickets",
                       dict(identifier="stu01", reason="无法访问邮箱")), 201)
    return applicant, req


@pytest.mark.parametrize("kind", ["permission", "recovery"])
def test_expired_assignee_returns_to_queue(app, kind):
    admin, temp, _ = reviewers(app)
    if kind == "permission":
        uid = payload(post(guest(app), "/api/auth/register", profile("admin")), 201)["user_id"]
        tid = payload(post(client(app, user=f"M{uid}"), "/api/me/tickets",
                           dict(capability="school", reason="校级业务")))["id"]
    else:
        tid = recovery(app)[1]["id"]
    url = f"/api/admin/reviews/{tid}"
    payload(post(temp, url+"/claim", dict(version=1)))
    set_clock(app, "24 08:04:59")
    assert not payload(admin.get("/api/admin/reviews?tab=mine"))["items"]
    set_clock(app, "24 08:05:00")
    items = payload(admin.get("/api/admin/reviews?tab=mine"))["items"]
    assert len(items) == 1 and items[0]["assignee_id"] is None
    assert items[0]["may_claim"] and items[0]["may_handle"]
    assert items[0]["version"] == 3 and items[0]["events"][-1]["action"] == "release"
    assert not payload(temp.get("/api/admin/reviews"))["items"]
    assert "尚未认领" in admin.get("/admin/reviews?tab=mine").get_data(as_text=True)
    set_clock(app, "25 08:06:00")
    with app.app_context(), transaction() as db:
        deadlines(db)
        deadlines(db)
        assert [r[0] for r in db.execute("""
            SELECT user_id FROM recipients JOIN notifications ON notice_id=id
            WHERE event_key LIKE 'ticket:alert:%'""")] == [1]
    payload(post(admin, url+"/claim", dict(version=2)), 409, "REV01")
    payload(post(admin, url+"/claim", dict(version=3)))
    payload(post(admin, url+"/decision", dict(version=4, action="approve")))
    assert scalar(app, "SELECT state FROM tickets") == "approved"
    assert scalar(app, "SELECT count(*) FROM ticket_events WHERE action='release'") == 1


def test_revoke_during_supplement(app):
    admin, temp, gid = reviewers(app)
    applicant, req = recovery(app)
    path = f"/api/admin/reviews/{req['id']}/decision"
    payload(post(temp, path, dict(version=1, action="supplement", comment="补交材料")))
    payload(admin.delete(f"/api/admin/grants/{gid}", json={}, headers={"X-CSRF-Token":TOKEN}))
    assert scalar(app, "SELECT count(*) FROM ticket_events WHERE action='release'") == 1
    assert scalar(app, "SELECT state FROM tickets") == "supplement"
    payload(post(applicant, "/api/recovery/supplement", dict(
        credential=req["credential"], reason="补交材料")))
    payload(post(admin, path, dict(version=4, action="approve")))


def test_revoke_expired_grant_keeps_valid_assignment(app):
    admin, temp, gid = reviewers(app)
    set_clock(app, "24 08:05:00")
    payload(post(admin, "/api/admin/grants", dict(user_id=2, capability="system")))
    tid = recovery(app)[1]["id"]
    payload(post(temp, f"/api/admin/reviews/{tid}/claim", dict(version=1)))
    payload(admin.delete(f"/api/admin/grants/{gid}", json={}, headers={"X-CSRF-Token":TOKEN}))
    assert scalar(app, "SELECT assignee_id FROM tickets") == 2
    assert scalar(app, "SELECT version FROM tickets") == 2
