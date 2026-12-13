from tests.support import client, page, payload, post, scalar


PATH = "/api/me/participation-tickets"
SCORE = "SELECT COALESCE(sum(amount),0) FROM credit_ledger WHERE activity_id=26 AND student_id=?"


def submit(c, uid, record=None):
    rid = scalar(c.application, "SELECT id FROM registrations WHERE activity_id=26 AND student_id=?", (uid,))
    body = dict(kind="appeal", reason="请复核现场名单", registration_id=rid, record_id=record)
    return payload(post(c, PATH, body))["ticket_id"]


def review(admin, tid, current, target):
    path = f"/api/admin/reviews/{tid}"
    data = dict(comment="核对现场登记表", target=target)
    preview = payload(post(admin, path+"/adjustment-preview", data))
    assert (preview["current"], preview["target"], preview["delta"]) == (current, target, target-current)
    data.update(action="approve", version=1, preview_token=preview["preview_token"])
    payload(post(admin, path+"/decision", {**data, "comment":"不同的核实结果"}), 409, "REV02")
    assert scalar(admin.application, "SELECT count(*) FROM point_records WHERE ticket_id=?", (tid,)) == 0
    payload(post(admin, path+"/decision", data))


def test_appeal_debit_restore_limit_and_expiry(app):
    c = client(app, "D6")
    admin = client(app, user="M1")
    original = scalar(app, "SELECT id FROM credit_ledger WHERE activity_id=26 AND student_id=3")
    assert "积分申诉" in page(c, "/me/points")
    tid = submit(c, 3, original)
    path = f"/api/admin/reviews/{tid}/adjustment-preview"
    payload(post(admin, path, dict(target=3, comment="超额")), 400, "REQ01")
    payload(post(client(app, user="M2"), path, dict(target=1, comment="越权")), 403, "AUTH03")
    review(admin, tid, 2, 0)
    assert scalar(app, SCORE, (3,)) == 0
    assert "-2 分" in page(c, "/me/points")
    adjustment = scalar(app, "SELECT id FROM point_records WHERE ticket_id=?", (tid,))
    review(admin, submit(c, 3, adjustment), 0, 1)
    assert scalar(app, SCORE, (3,)) == 1
    assert scalar(app, "SELECT amount FROM point_records WHERE id=?", (original,)) == 2
    app.config["CLOCK"] = lambda: "2027-01-03 16:05:00"
    rid = scalar(app, "SELECT id FROM registrations WHERE activity_id=26 AND student_id=3")
    payload(post(c, PATH, dict(kind="appeal", reason="已过期", registration_id=rid, record_id=original)),
            409, "TKT01")


def test_missing_credit_no_forged_checkin(app):
    c = client(app, "D6", "S29")
    admin = client(app, user="M1")
    assert "积分申诉" in page(c, "/me/registrations")
    review(admin, submit(c, 31), 0, 2)
    assert scalar(app, SCORE, (31,)) == 2
    assert scalar(app, "SELECT count(*) FROM checkins c JOIN registrations r ON c.registration_id=r.id "
                       "WHERE r.activity_id=26 AND r.student_id=31") == 0
    assert "+2 分" in page(c, "/me/points")
    assert "积分申诉" not in page(c, "/me/registrations")
