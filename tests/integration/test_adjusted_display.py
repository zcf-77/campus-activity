from tests.integration.test_appeal_v3 import review, submit
from tests.support import client, page, scalar


def test_zero_and_restored_net_credit(app):
    c = client(app, "D6")
    admin = client(app, user="M1")
    record = scalar(app, "SELECT id FROM credit_ledger WHERE activity_id=26 AND student_id=3")
    assert "12月27日 16:05 到账 2 分" in page(c, "/activities/26")
    tid = submit(c, 3, record)
    app.config["CLOCK"] = lambda: "2026-12-28 12:30:00"
    review(admin, tid, 2, 0)
    detail = page(c, "/activities/26")
    assert "积分已调整" in detail and "12月28日 12:30 调整后 0 分" in detail
    assert "到账 0 分" not in detail
    mine = page(c, "/me/registrations?activity_id=26")
    assert "0 分 · 已调整" in mine and "+0 分" not in mine
    assert "-2 分" in page(c, "/me/points")
    adjustment = scalar(app, "SELECT id FROM point_records WHERE ticket_id=?", (tid,))
    app.config["CLOCK"] = lambda: "2026-12-28 13:15:00"
    review(admin, submit(c, 3, adjustment), 0, 2)
    assert "12月28日 13:15 调整后 2 分" in page(c, "/activities/26")
    assert "2 分 · 已调整" in page(c, "/me/registrations?activity_id=26")


def test_adjustment_without_original_credit(app):
    c = client(app, "D6", "S29")
    admin = client(app, user="M1")
    review(admin, submit(c, 31), 0, 2)
    detail = page(c, "/activities/26")
    assert "积分已调整" in detail and "调整后 2 分" in detail
    assert "2 分 · 已调整" in page(c, "/me/registrations?activity_id=26")
