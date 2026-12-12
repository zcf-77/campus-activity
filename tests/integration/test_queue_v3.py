from app.db import transaction
from tests.conftest import set_clock
from tests.support import client, post, payload, page, scalar, REG

LIST = "/api/activities/26/waitlist"
PREVIEW = "/api/activities/26/registration-preview"


def full(app):
    c = client(app, "D3")
    set_clock(app, "26 11:00:00")
    with app.app_context(), transaction() as db:
        db.execute("UPDATE activities SET wait_enabled=1")
    return c, client(app, user="S31"), client(app, user="S32")


def quit_one(app, c):
    rid = scalar(app, "SELECT id FROM registrations WHERE student_id=3")
    result = payload(post(c, f"{REG}/{rid}/withdraw"))
    assert result["remaining"] == 0 and not result["can_register"]


def test_hold_exclusive_and_confirm(app):
    c, first, second = full(app)
    assert "加入候补" in page(first, "/activities/26")
    row = payload(post(first, LIST))
    assert payload(post(first, LIST))["id"] == row["id"]
    assert row["position"] == 1
    quit_one(app, c)
    assert "确认递补" in page(first, "/home")
    assert "留位待确认" in page(first, "/me/registrations?status=queue")
    assert "确认递补" in page(first, "/activities/26")
    assert post(second, REG).json["code"] == "REG03"
    assert post(first, REG).json["code"] == "REG03"
    set_clock(app, "26 11:14:59")
    wid = row["id"]
    token = payload(post(first, PREVIEW, {"wait_id":wid}))["preview_token"]
    url = f"{LIST}/{wid}/confirm"
    receipt = payload(post(first, url, {"preview_token":token}), 201)
    assert payload(post(first, url, {"preview_token":token}))["registration_id"] == receipt["registration_id"]
    assert scalar(app, "SELECT COUNT(*) FROM registrations WHERE withdrawn_at IS NULL") == 30


def test_expiry_and_cutoff(app):
    c, first, second = full(app)
    wid = payload(post(first, LIST))["id"]
    assert payload(post(second, LIST))["position"] == 2
    quit_one(app, c)
    set_clock(app, "26 11:15:00")
    payload(post(first, f"{LIST}/{wid}/confirm"), 409, "WAIT01")
    assert payload(second.get(LIST+"/me"))["held_until"] == "2026-12-26 11:30:00"
    assert payload(first.get(LIST+"/me"))["state"] == "expired"
    set_clock(app, "26 12:00:00")
    assert payload(second.get(LIST+"/me"))["state"] == "expired"
    assert scalar(app, "SELECT COUNT(*) FROM notifications WHERE event_key LIKE 'queue.hold:%'") == 2


def test_leave_rejoin_and_end_cap(app):
    c, first, second = full(app)
    wid = payload(post(first, LIST))["id"]
    next_id = payload(post(second, LIST))["id"]
    payload(post(first, f"{LIST}/{wid}/leave"))
    assert payload(post(first, LIST))["position"] == 2
    set_clock(app, "26 11:55:00")
    quit_one(app, c)
    assert payload(second.get(LIST+"/me"))["held_until"] == "2026-12-26 12:00:00"
    payload(post(second, f"{LIST}/{next_id}/leave"))
    assert payload(first.get(LIST+"/me"))["state"] == "held"
