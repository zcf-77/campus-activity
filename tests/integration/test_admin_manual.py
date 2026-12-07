from tests.support import TOKEN, client, page, scalar


def test_manual_checkin_first_record_and_replay(app):
    c = client(app, "D4", "M1")
    route = "/admin/attendance?activity_id=26&state=absent"
    assert 'data-testid="checkins-manual"' in page(c, route)
    target = scalar(app, "SELECT MAX(id) FROM registrations")
    headers = {"X-CSRF-Token": TOKEN, "Idempotency-Key": "checked-at-gate"}
    path = "/api/admin/activities/26/checkins"
    data = {"registration_id": target, "reason": "现场证件核验"}
    assert c.post(path, json=dict(data, reason=" "), headers=headers).status_code == 422
    for replay in (False, True):
        result = c.post(path, json=data, headers=headers).get_json()["data"]
        assert result["method"] == "manual" and result["replayed"] is replay
    assert scalar(app, "SELECT COUNT(*) FROM checkins WHERE method='manual'") == 1
    assert "共 1 条" in page(c, route)


def test_manual_checkin_limited_to_active_owner(app):
    path = "/api/admin/activities/26/checkins"
    headers = {"X-CSRF-Token": TOKEN, "Idempotency-Key": "verify-student"}
    c = client(app, "D1", "M1")
    data = {"registration_id": scalar(app, "SELECT MIN(id) FROM registrations"), "reason": "核实"}
    assert c.post(path, json=data, headers=headers).status_code == 409
    assert client(app, user="M2").post(path, json=data, headers=headers).status_code == 404
    assert scalar(app, "SELECT COUNT(*) FROM checkins") == 0
