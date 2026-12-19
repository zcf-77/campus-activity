import pytest

from app.db import get_db
from tests.acceptance.account_checks import add_grant, guest, profile
from tests.integration.test_students_v2 import headers
from tests.support import client, payload, post, rows, scalar

UNITS = "/api/admin/units"


@pytest.fixture
def directory(app):
    manager = client(app, "D0", "M1")
    add_grant(app, "system")
    ids = {}
    for kind, target in (("college", "综合学院"), ("department", "新行政部")):
        for name in ("理学院", target):
            ids[kind, name] = payload(post(manager, UNITS, dict(kind=kind, name=name)))["id"]
    data = dict(profile("admin"), department="理学院", unit_type="college")
    uid = payload(post(guest(app), "/api/auth/register", data), 201)["user_id"]
    return manager, ids, uid


@pytest.mark.parametrize("change", [{"enabled": False}, {"name": "新理学院"}])
def test_linked_college_cannot_change_but_unrelated_department_can(app, directory, change):
    manager, ids, uid = directory
    for kind, status, code in (("college", 409, "REV01"), ("department", 200, "OK")):
        url = f"{UNITS}/{ids[kind, '理学院']}"
        payload(manager.patch(url, json=dict(change, version=1), headers=headers()), status, code)
    assert scalar(app, "SELECT department FROM users WHERE id=?", (uid,)) == "理学院"


def test_mapping_college_moves_students_and_admin_only(app, directory):
    manager, ids, uid = directory
    data = dict(profile(), college="理学院", identifier="90128", mobile="13800009991", email="u@example.org")
    student = payload(post(guest(app), "/api/auth/register", data), 201)["user_id"]
    result = payload(post(manager, f"{UNITS}/{ids['college', '综合学院']}/map", dict(version=1, source="理学院")))
    assert result["count"] == 2
    assert scalar(app, "SELECT college FROM users WHERE id=?", (student,)) == "综合学院"
    assert tuple(rows(app, "SELECT unit_type,department FROM users WHERE id=?", (uid,))[0]) == ("college", "综合学院")
    assert not scalar(app, "SELECT enabled FROM units WHERE id=?", (ids["college", "理学院"],))


def test_department_mapping_keeps_college_admin(app, directory):
    manager, ids, uid = directory
    data = dict(profile("admin"), department="理学院", unit_type="department",
                identifier="newdept", mobile="13800009992", email="dept@example.org")
    other = payload(post(guest(app), "/api/auth/register", data), 201)["user_id"]
    result = payload(post(manager, f"{UNITS}/{ids['department', '新行政部']}/map", dict(version=1, source="理学院")))
    assert result["count"] == 1
    assert scalar(app, "SELECT department FROM users WHERE id=?", (other,)) == "新行政部"
    assert scalar(app, "SELECT department FROM users WHERE id=?", (uid,)) == "理学院"


def test_dual_account_migrates_both_fields_once(app, directory):
    manager, ids, uid = directory
    with app.app_context():
        get_db().execute("UPDATE users SET dual=1,college=department WHERE id=?", (uid,))
    before = scalar(app, "SELECT version FROM users WHERE id=?", (uid,))
    result = payload(post(manager, f"{UNITS}/{ids['college', '综合学院']}/map", dict(version=1, source="理学院")))
    assert result["count"] == 1
    row = rows(app, "SELECT college,department,version FROM users WHERE id=?", (uid,))[0]
    assert tuple(row) == ("综合学院", "综合学院", before + 1)
