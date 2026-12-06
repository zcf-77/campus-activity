from app.db import get_db
from tests.support import ADMIN, FORM, TOKEN, client, page, scalar

from tests.integration.test_admin_publish import _preview


def edit_values(app):
    with app.app_context():
        db = get_db()
        db.execute("UPDATE activities SET category='志愿服务', organizer='校团委' WHERE id=26")
    return dict(FORM, organizer="校团委", category="志愿服务", action="update", version=1)


def test_edit_rechecks_registration_and_capacity(app):
    c = client(app, "D1", "M1")
    data = edit_values(app)
    assert "活动地点" in page(c, ADMIN + "/26/edit")
    for key, value, code in (("points", "3", "ACT07"), ("capacity", "17", "ACT09")):
        result = _preview(c, dict(data, activity_id=26, **{key: value}))
        assert result.get_json()["code"] == code
    data.update(location="图书馆")
    result = _preview(c, dict(data, activity_id=26)).get_json()["data"]
    assert result["affected_count"] == 18
    with app.app_context():
        get_db().execute("UPDATE registrations SET withdrawn_at='2026-12-26 10:00:00' WHERE student_id=4")
    form = dict(data, csrf_token=TOKEN, request_key="edited", preview_token=result["preview_token"])
    assert c.post(ADMIN + "/26", data=form).status_code == 409
    assert scalar(app, "SELECT location FROM activities WHERE id=26") == FORM["location"]


def test_roster_tabs_and_owner_boundary(app):
    c = client(app, "D4", "M1")
    assert 'data-testid="activities-next"' in page(c, ADMIN + "/26?tab=roster")
    assert "共 2 条" in page(c, ADMIN + "/26?tab=attendance&state=absent")
    assert client(app, user="M2").get(ADMIN + "/26?tab=logs").status_code == 404
