from app.db import get_db
from tests.conftest import set_clock
from tests.support import SETTLE, client, page, payload, post, scalar


def test_settlement_time_pending_and_snapshot_version(app):
    admin = client(app, "D5", "M1")
    c = client(app, user="S29")
    set_clock(app, "27 15:59:59")
    payload(admin.get(SETTLE), 409, "SET04")
    assert "开放结算" in page(admin, "/admin/settlements")
    rid = scalar(app, "SELECT id FROM registrations WHERE student_id=31")
    payload(post(c, "/api/me/participation-tickets",
                 dict(kind="makeup",registration_id=rid,reason="已到场")))
    set_clock(app, "27 16:00:00")
    payload(admin.get(SETTLE), 409, "SET04")
    assert "待审补签" in page(admin, "/admin/settlements")
    payload(post(admin, "/api/admin/activities/26/checkins", dict(registration_id=rid,reason="已核实")))
    token = payload(admin.get(SETTLE))["preview_token"]
    with app.app_context():
        get_db().execute("UPDATE activities SET version=version+1 WHERE id=26")
    payload(post(admin, SETTLE, {"preview_token":token}), 409, "REV02")
    payload(post(admin, SETTLE))
    assert scalar(app, "SELECT total FROM settlements WHERE activity_id=26") == 58
    assert scalar(app, "SELECT COUNT(*) FROM point_records WHERE settlement_id IS NOT NULL") == 29
