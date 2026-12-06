import json

from tests.support import ADMIN, FORM, TOKEN, client, page, scalar


PREVIEW = "/api/admin/activities/preview"


def _preview(c, data):
    return c.post(PREVIEW, json=data, headers={"X-CSRF-Token": TOKEN})


def test_immediate_preview_automatic_and_replay(app):
    c = client(app, "D0", "M1")
    assert "时间设置说明" in page(c, ADMIN + "/new")
    data = dict(FORM, organizer="校团委", category="志愿服务",
                start_at="2026-12-24T09:00", end_at="2026-12-24T09:15",
                schedule_mode={"immediate": True, "lead_minutes": 120,
                               "offset_minutes": 0, "duration_minutes": 30})
    result = _preview(c, data).get_json()["data"]
    assert result["schedule"]["reg_end"] == "2026-12-24 09:00:00"
    assert result["schedule"]["checkin_end"] == "2026-12-24 09:15:00"
    assert scalar(app, "SELECT COUNT(*) FROM activities") == 0
    form = dict(data, schedule_mode=json.dumps(data["schedule_mode"]), csrf_token=TOKEN,
                preview_token=result["preview_token"], request_key="new-test")
    assert c.post(ADMIN, data=dict(form, points="10")).status_code == 409
    for _ in range(2):
        assert c.post(ADMIN, data=form).status_code == 303
    assert scalar(app, "SELECT COUNT(*) FROM activities") == 1


def test_publishing_requires_fields_and_preview(app):
    c = client(app, "D0", "M1")
    data = dict(FORM, organizer="校团委", category="志愿服务")
    response = _preview(c, dict(data, checkin_end="2026-12-26T16:01"))
    assert response.status_code == 422 and response.get_json()["code"] == "ACT06"
    assert _preview(c, dict(data, organizer="")).status_code == 422
    response = c.post(ADMIN, data=dict(data, request_key="missing", csrf_token=TOKEN))
    assert response.status_code == 409
    assert scalar(app, "SELECT COUNT(*) FROM activities") == 0
