"""账号、受限会话与导入边界。M1、M2 在各测试独立取得账号或公告授权。"""
from io import BytesIO
from uuid import uuid4

import pytest
from openpyxl import Workbook

from app.db import get_db
from app.students.sheet import TITLES
from tests.conftest import PASSWORD, set_clock
from tests.support import REG, TOKEN, client, page, payload, post, scalar

STUDENTS = "/api/admin/students"
NOTICES = "/api/admin/notices"
CAMPUS = {"kind": "campus", "title": "全校活动", "body": "请查看最新安排"}


def accounts(app, scene="D0"):
    manager = client(app, scene, "M1")
    with app.app_context():
        get_db().executemany("INSERT INTO admin_grants VALUES(?,?,'2026-12-01 00:00:00')",
                             [(1, "student_manage"), (2, "campus_publish")])
    return manager


def test_q002_q003_grants_are_independent_and_checked_again(app):
    manager = accounts(app, "D1")
    publisher = client(app, user="M2")
    preview = payload(post(publisher, NOTICES + "/preview", CAMPUS))
    payload(post(publisher, NOTICES, {**CAMPUS, "preview_token": preview["preview_token"]}), 201)
    payload(post(publisher, STUDENTS + "/import-preview"), 403, "AUTH03")
    payload(post(publisher, STUDENTS + "/3/reset-password", {"version": 1}), 403, "AUTH03")
    page(manager, "/admin/students")
    payload(post(manager, NOTICES + "/preview", CAMPUS), 403, "AUTH03")
    with app.app_context():
        get_db().execute("DELETE FROM admin_grants WHERE admin_id=1")
    response = manager.patch(STUDENTS + "/3", json={"version": 1, "name": "修改"},
                             headers={"X-CSRF-Token": TOKEN, "Idempotency-Key": uuid4().hex})
    payload(response, 403, "AUTH03")
    assert scalar(app, "SELECT version FROM users WHERE id=3") == 1


def status(manager, uid, enabled, version):
    path = f"{STUDENTS}/{uid}/status"
    data = {"enabled": enabled, "version": version}
    ctx = payload(post(manager, path + "-preview", data))
    return payload(post(manager, path, {**data, "preview_token": ctx["preview_token"]}))


def test_q007_disabled_sessions_stay_invalid(app):
    manager = accounts(app, "D1")
    old = client(app, user="S02")
    stale = client(app, user="S02")
    rid = scalar(app, "SELECT id FROM registrations WHERE student_id=4")
    path = f"{REG}/{rid}/withdraw"
    row = status(manager, 4, False, 1)
    payload(post(old, path), 401, "AUTH01")
    status(manager, 4, True, row["version"])
    payload(post(stale, path), 401, "AUTH01")
    assert scalar(app, "SELECT count(*) FROM registrations WHERE withdrawn_at IS NULL") == 17
    assert scalar(app, f"SELECT withdrawn_at FROM registrations WHERE id={rid}")


@pytest.mark.parametrize("length", [7, 8, 11, 12, 14, 15, 64, 65])
def test_q008_password_boundaries(app, length):
    c = client(app, "D0")
    value = ("Kite8!Fern74"*6)[:length]
    data = {"current_password": PASSWORD, "new_password": value, "confirm_password": value}
    if length == 12:
        for changes in ({"current_password": "错误"}, {"confirm_password": "不一致"}):
            payload(post(c, "/api/me/password", {**data, **changes}), 422, "USR02")
    if 8 <= length <= 64:
        assert payload(post(c, "/api/me/password", data))["login_required"]
    else:
        payload(post(c, "/api/me/password", data), 422, "USR02")


def login(app, password):
    browser = app.test_client()
    page(browser, "/login")
    with browser.session_transaction() as session:
        token = session["csrf_token"]
    response = browser.post("/login", data={"account": "stu01", "password": password, "csrf_token": token})
    return browser, response


@pytest.mark.parametrize("at,accepted", [("25 07:59:59", True), ("25 08:00:00", False)])
def test_q010_q011_reset_expiry_and_single_claim(app, at, accepted):
    manager = accounts(app)
    reset = STUDENTS + "/3/reset-password"
    first = payload(post(manager, reset, {"version": 1}))
    second = payload(post(manager, reset, {"version": first["version"]}))
    assert login(app, first["temporary_password"])[1].status_code == 422
    set_clock(app, at)
    browser, response = login(app, second["temporary_password"])
    if accepted:
        assert response.location == "/login" and "设置新密码" in page(browser, "/login")
        payload(browser.get("/api/me/messages"), 403, "AUTH05")
        assert login(app, second["temporary_password"])[1].status_code == 403
        set_clock(app, "25 08:00:00")
        assert browser.get("/me/points").location == "/login"
    else:
        assert response.status_code == 403


def raw_file(size=3, extra=False, formula=False, blank=False):
    book = Workbook()
    book.active.append(TITLES)
    if extra:
        book.create_sheet("附表")
    if blank:
        book.active.append([])
    for i in range(size):
        name = "=B3" if formula and i == 0 else f"学生{i}"
        book.active.append([f"{i:06d}", name, "学院", "专业", "班级"])
    buf = BytesIO()
    book.save(buf)
    return buf.getvalue()


def upload(c, raw, token=None):
    form = {"file": (BytesIO(raw), "学生表.xlsx")}
    if token:
        form["preview_token"] = token
    return c.post(STUDENTS + ("/import" if token else "/import-preview"), data=form,
                  headers={"X-CSRF-Token": TOKEN, "Idempotency-Key": uuid4().hex})


def test_q013_rollback_and_preview_timeout(app):
    c = accounts(app)
    raw = raw_file()
    preview = payload(upload(c, raw))
    set_clock(app, "24 08:10:00")
    payload(upload(c, raw, preview["preview_token"]), 409, "REV02")
    second = payload(upload(c, raw))
    payload(post(c, STUDENTS, second["items"][-1]), 201)
    payload(upload(c, raw, second["preview_token"]), 409, "USR03")
    assert scalar(app, "SELECT count(*) FROM users WHERE student_no IN ('000000','000001')") == 0


def test_q014_xlsx_limits(app):
    c = accounts(app)
    assert payload(upload(c, raw_file(500)))["count"] == 500
    payload(upload(c, raw_file(501)), 422, "USR04")
    payload(upload(c, raw_file(extra=True)), 422, "USR04")
    payload(upload(c, raw_file() + bytes(2 * 1024 * 1024)), 413, "FILE01")
    assert scalar(app, "SELECT count(*) FROM users WHERE role='student'") == 32


def test_q099_blank_formula_and_changed_file(app):
    c = accounts(app)
    bad = upload(c, raw_file(blank=True, formula=True))
    payload(bad, 422, "USR04")
    assert bad.json["errors"]["rows"][0]["row"] == 3
    good = raw_file(blank=True)
    preview = payload(upload(c, good))
    assert preview["count"] == 3
    payload(upload(c, raw_file(4), preview["preview_token"]), 409, "REV02")
    created = payload(upload(c, good, preview["preview_token"]), 201)
    assert created["created_count"] == 3
    assert scalar(app, "SELECT count(*) FROM users WHERE student_no='000000'") == 1
    assert "000000" in page(c, "/admin/students?q=000000&college=学院&major=专业&class_name=班级")
    assert not scalar(app, "SELECT count(*) FROM request_receipts WHERE result LIKE '%temporary_password%'")
