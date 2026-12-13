"""活动通知、公告成员快照、已读边界与到时提醒。"""
from app.db import get_db
from app.inbox.reminders import scan
from tests.conftest import set_clock
from tests.support import REG, client, page, payload, post, scalar
from tests.integration.test_account_boundaries import CAMPUS, NOTICES, accounts, status

MESSAGES = "/api/me/messages"
DATA = {"kind": "activity", "scope": "all", "activity_id": 26, "title": "活动提醒", "body": "请提前入场"}


def publish(c, data):
    preview = payload(post(c, NOTICES+"/preview", data))
    return payload(post(c, NOTICES, {**data, "preview_token": preview["preview_token"]}), 201)


def test_q004_q045_unread_is_personal(app):
    admin = client(app, "D1", "M1")
    message = publish(admin, DATA)
    owner = client(app, user="S02")
    outsider = client(app, user="S01")
    path = MESSAGES + "/" + str(message["notice_id"])
    payload(outsider.get(path), 404, "RES01")
    payload(post(outsider, path + "/read"), 404, "RES01")
    payload(outsider.get("/api/admin/students/4"), 403, "AUTH03")
    assert payload(owner.get(MESSAGES))["unread_count"] == 1
    first = payload(post(owner, path + "/read"))
    set_clock(app, "26 10:02:00")
    assert payload(post(owner, path + "/read"))["read_at"] == first["read_at"]
    row = payload(admin.get(NOTICES+"/"+str(message["notice_id"])))
    assert (row["read_count"], row["unread_count"]) == (1, 17)


def test_q041_activity_scopes(app):
    admin = client(app, "D3", "M1")
    with app.app_context():
        db = get_db()
        db.execute("""
            INSERT INTO checkins (registration_id,checked_at)
            SELECT id,'2026-12-26 14:08:00' FROM registrations
            WHERE activity_id=26 AND student_id BETWEEN 3 AND 29
        """)
    set_clock(app, "26 14:20:00")
    for scope, count in [("all", 30), ("present", 27), ("absent", 3)]:
        result = publish(admin, {**DATA, "scope": scope})
        assert result["count"] == count
    assert scalar(app, "SELECT count(*) FROM recipients WHERE notice_id=? AND user_id IN (30,31,32)",
                  (result["notice_id"],)) == 3


def test_q043_reject_empty_messages_and_audiences(app):
    admin = client(app, "D1", "M1")
    for change, http, code in [({"scope": "present"}, 409, "MSG02"),
                               ({"title": "   "}, 422, "MSG01"), ({"body": "长"*2001}, 422, "MSG01")]:
        payload(post(admin, NOTICES+"/preview", {**DATA, **change}), http, code)
    assert scalar(app, "SELECT count(*) FROM notifications") == 0


def test_q047_announcement_does_not_retroactively_add_users(app):
    manager = accounts(app)
    publisher = client(app, user="M2")
    disabled = status(manager, 34, False, 1)
    announcement = publish(publisher, CAMPUS)
    assert announcement["count"] == 31
    status(manager, 34, True, disabled["version"])
    assert not scalar(app, "SELECT count(*) FROM recipients WHERE user_id=34")
    assert CAMPUS["title"] in page(client(app), "/home")


def test_q097_full_and_time_reminders_are_delivered_once(app):
    admin = client(app, "D2", "M1")
    student = client(app, user="S30")
    receipt = payload(post(student, REG), 201)
    payload(post(student, REG+"/"+str(receipt["registration_id"])+"/withdraw"))
    payload(post(student, REG), 201)
    set_clock(app, "26 13:30:00")
    assert "即将签到" in page(admin, "/admin")
    for time in ("26 14:00:00", "27 16:00:00"):
        set_clock(app, time)
        with app.app_context():
            scan()
            scan()
    result = payload(admin.get(MESSAGES))
    assert result["unread_count"] == 3
    assert {r["title"] for r in result["items"]} == {"活动已满员", "签到已开放", "活动待结算"}


def test_resume_after_closed_window(app):
    admin = client(app, "D5", "M1")
    with app.app_context():
        scan()
        scan()
    result = payload(admin.get(MESSAGES))
    assert result["unread_count"] == 1
    assert result["items"][0]["title"] == "活动待结算"
