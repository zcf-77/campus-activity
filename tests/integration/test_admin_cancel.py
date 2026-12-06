from tests.integration.test_admin_edit import edit_values
from tests.integration.test_admin_publish import _preview
from tests.support import ADMIN, TOKEN, client, scalar

PATH = "/api/admin/activities/26"
HEADERS = {"X-CSRF-Token": TOKEN, "Idempotency-Key": "cancel-once"}


def test_notice_exit_and_cancel(app):
    c = client(app, "D1", "M1")
    update = dict(edit_values(app), location="体育场")
    token = _preview(c, dict(update, activity_id=26)).get_json()["data"]["preview_token"]
    response = c.post(ADMIN + "/26", data=dict(update, request_key="update26",
                                               csrf_token=TOKEN, preview_token=token))
    assert response.status_code == 303
    assert scalar(app, "SELECT SUM(change_exit) FROM registrations") == 18
    assert scalar(app, "SELECT COUNT(*) FROM recipients") == 18

    data = {"version": 2, "reason": "因天气取消"}
    result = c.post(PATH + "/cancel-preview", json=data, headers=HEADERS).get_json()["data"]
    assert result["affected_count"] == 18
    data["preview_token"] = result["preview_token"]
    for _ in range(2):
        response = c.post(PATH + "/cancel", json=data, headers=HEADERS)
        assert response.status_code == 200 and response.get_json()["data"]["count"] == 18
    assert scalar(app, "SELECT COUNT(*) FROM recipients") == 36
    assert scalar(app, "SELECT COUNT(*) FROM registrations") == 18
    assert scalar(app, "SELECT checkin_code FROM activities WHERE id=26") is None
    assert scalar(app, "SELECT status FROM activities WHERE id=26") == "cancelled"


def test_cancel_closed_and_delete_draft_only(app):
    c = client(app, "D3", "M1")
    data = {"version": 1, "reason": "不可提前结束"}
    assert c.post(PATH + "/cancel-preview", json=data, headers=HEADERS).status_code == 409
    c = client(app, "L", "M1")
    assert c.delete(PATH, json={"version": 1}, headers=HEADERS).status_code == 409
    draft = "/api/admin/activities/29"
    response = c.delete(draft, json={"version": 1}, headers=HEADERS)
    assert response.status_code == 200 and response.get_json()["data"]["deleted"]
    assert scalar(app, "SELECT COUNT(*) FROM activities WHERE id=29") == 0
