from app.db import transaction
from tests.support import client, post, page, payload, scalar, REG


def test_scope_checked_on_preview_and_commit(app):
    c = client(app, "D1", "S20")
    preview = REG.replace("registrations", "registration-preview")
    state = payload(post(c, preview))
    with app.app_context(), transaction() as db:
        db.execute("INSERT INTO activity_scopes(activity_id,college) VALUES(26,'公共艺术学院')")
    assert "范围不符" in page(c, "/activities/26")
    assert 'data-activity-id="26"' not in page(c, "/activities?eligible=1")
    payload(post(c, preview), 403, "AUTH03")
    payload(post(c, REG, {"preview_token": state["preview_token"]}), 403, "AUTH03")
    with app.app_context(), transaction() as db:
        db.execute("UPDATE users SET college='公共艺术学院' WHERE id=22")
    payload(post(c, REG), 201)
    assert scalar(app, "SELECT scope_snapshot FROM registrations WHERE student_id=22") == "公共艺术学院"
