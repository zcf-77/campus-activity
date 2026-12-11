"""T01–T25 会话、活动维护与列表。"""
import re

import pytest

from app.db import get_db
from tests.conftest import PASSWORD, TITLES, add_activity, load_snapshot
from tests.support import (ADMIN, CODE, FORM, REG, SETTLE, STUDENT, client,
                           form, page, payload, post, rows, scalar)


def login(app, account, password=PASSWORD):
    c = app.test_client()
    page(c, "/login")
    with c.session_transaction() as session:
        token = session["csrf_token"]
    r = c.post("/login", data=dict(account=account, password=password, csrf_token=token))
    return c, r, token


def test_T01_redirect(app):
    load_snapshot(app, "D0")
    r = app.test_client().get("/")
    assert (r.status_code, r.location) == (302, "/login")
    for user, dest in [("M1", "/admin"), ("S01", "/home")]:
        c = client(app, user=user)
        for path in ("/", "/login"):
            assert c.get(path).location == dest


@pytest.mark.parametrize("account,dest", [("  stu01  ", "/home"), ("admin01", "/admin")])
def test_T02_login(app, account, dest):
    load_snapshot(app, "D0")
    c, r, old_token = login(app, account)
    assert (r.status_code, r.location) == (303, dest)
    with c.session_transaction() as session:
        assert session["user_id"] == (1 if dest == "/admin" else 3)
        assert session["csrf_token"] and session["csrf_token"] != old_token


@pytest.mark.parametrize("account,password", [("stu01", PASSWORD+"!"), ("", PASSWORD),
                                              ("a"*33, PASSWORD), ("stu01", PASSWORD+" ")])
def test_T03_invalid_login(app, account, password):
    load_snapshot(app, "D0")
    c, r, _ = login(app, account, password)
    assert r.status_code == 422 and "账号或密码错误" in r.text
    assert account in r.text and password not in r.text
    with c.session_transaction() as session:
        assert "user_id" not in session


def test_T04_logout(app):
    c = client(app, "D1")
    assert c.get("/me/registrations").cache_control.no_store
    for _ in range(2):
        r = form(c, {}, "/logout")
        assert (r.status_code, r.location) == (303, "/login")
        assert c.get("/me/registrations").location == "/login"


def test_T05_expired(app):
    load_snapshot(app, "D1")
    c = app.test_client()
    for r, status in [(c.get("/me/registrations"), 302), (form(c, FORM), 303)]:
        assert (r.status_code, r.location) == (status, "/login")
    payload(post(c, REG), 401, "AUTH01")
    assert scalar(app, "SELECT count(*) FROM registrations") == 18


def test_T06_roles(app):
    assert client(app, "D1").get(ADMIN).status_code == 403
    payload(post(client(app, user="M1"), REG), 403, "AUTH03")
    assert scalar(app, "SELECT count(*) FROM registrations") == 18


@pytest.mark.parametrize("token", ["", "expired"])
def test_T07_csrf(app, token):
    c = client(app, "D1", "M1")
    assert c.post(ADMIN, data={**FORM, **({"csrf_token": token} if token else {})}).status_code == 403
    headers = {"X-CSRF-Token": token} if token else {}
    payload(client(app).post(REG, json={}, headers=headers), 403, "AUTH04")
    assert scalar(app, "SELECT count(*) FROM registrations") == 18
    assert scalar(app, "SELECT count(*) FROM activities") == 1


def test_T08_hidden(app):
    c = client(app, "D1", "M1")
    with app.app_context():
        add_activity(get_db(), 28)
    assert client(app).get("/activities/99").status_code == 404
    r = c.get(ADMIN+"/28")
    assert r.status_code == 404 and TITLES[28] not in r.text
    payload(c.get(CODE.replace("26", "28")), 404, "RES01")


def test_T09_draft(app):
    c = client(app, "D0", "M1")
    page(c, ADMIN+"/new")
    r = form(c, {"title": TITLES[26], "action": "save"})
    row, = rows(app, "SELECT * FROM activities")
    assert (r.status_code, r.location) == (303, f"{ADMIN}/{row['id']}")
    assert row["status"] == "draft" and row["location"] is None and row["capacity"] is None
    assert TITLES[26] not in page(client(app), STUDENT)


def draft(app):
    with app.app_context():
        add_activity(get_db(), draft=True)


def test_T10_edit(app):
    c = client(app, "D0", "M1")
    draft(app)
    assert TITLES[26] in page(c, ADMIN+"/26/edit")
    for location in ("实验楼", ""):
        r = form(c, dict(title=TITLES[26], action="save", location=location), ADMIN+"/26")
        assert r.status_code == 303
        row, = rows(app, "SELECT id,location FROM activities")
        assert tuple(row) == (26, location or None)
        assert ("实验楼" in page(c, ADMIN+"/26/edit")) == bool(location)


@pytest.mark.parametrize("edit", [False, True])
def test_T11_publish(app, edit):
    c = client(app, "D0", "M1")
    if edit:
        draft(app)
    r = form(c, FORM, ADMIN+"/26" if edit else ADMIN)
    row, = rows(app, "SELECT * FROM activities")
    assert (r.status_code, r.location) == (303, f"{ADMIN}/{row['id']}")
    assert row["status"] == "published" and re.fullmatch("[0-9]{6}", row["checkin_code"])
    assert row["reg_start"] == "2026-12-24 09:00:00"
    assert TITLES[26] in page(client(app), STUDENT)


@pytest.mark.parametrize("bad", [{"title": "  "}, {"location": ""}, {"action": "bad"}])
def test_T12_missing(app, bad):
    r = form(client(app, "D0", "M1"), {**FORM, **bad})
    assert r.status_code == 422 and FORM["description"] in r.text
    assert scalar(app, "SELECT count(*) FROM activities") == 0


@pytest.mark.parametrize("field", ["points", "capacity"])
@pytest.mark.parametrize("value", ["1", "0", "-1", "1.5"])
@pytest.mark.parametrize("edit", [True, False])
def test_T14_positive_integer(app, field, value, edit):
    c = client(app, "D0", "M1")
    if edit:
        draft(app)
    changes = {field: value, "action": "save" if edit else "publish"}
    r = form(c, {**FORM, **changes}, ADMIN+"/26" if edit else ADMIN)
    if value == "1":
        assert r.status_code == 303 and scalar(app, f"SELECT {field} FROM activities") == 1
    else:
        assert r.status_code == 422
        assert scalar(app, "SELECT count(*) FROM activities") == int(edit)
        if edit:
            assert scalar(app, f"SELECT {field} FROM activities") is None


def test_T18_lists(app):
    c = client(app, "L")
    html = page(c, STUDENT)
    assert [i for i in sorted(TITLES, key=lambda i: html.find(TITLES[i]))
            if TITLES[i] in html] == [26, 27, 28, 25]
    html = page(c, STUDENT+"?status=open")
    assert [i for i in TITLES if TITLES[i] in html] == [26, 28]


def test_T19_return(app):
    c = client(app, "L")
    html = page(c, STUDENT+"/26?from=list&status=open")
    assert "status=open" in html and TITLES[26] in html and "12 / 30" in html
    assert "2 分" in html and all(t in html for t in ("报名时段", "活动时间", "签到时段"))
    assert c.get(STUDENT+"/29").status_code == 404


def test_T20_owned(app):
    c = client(app, "L", "M1")
    for status, ids in [("all", [25, 26, 27, 29]), ("draft", [29]),
                        ("published", [25, 26, 27]), ("settled", [25])]:
        html = page(c, ADMIN+"?status="+status)
        assert [i for i in TITLES if TITLES[i] in html] == ids


@pytest.mark.parametrize("snapshot", ["D1", "D6"])
def test_T21_locked(app, snapshot):
    c = client(app, snapshot, "M1")
    before = rows(app, "SELECT * FROM activities")
    assert c.get(ADMIN+"/26/edit").status_code == (200 if snapshot == "D1" else 409)
    assert form(c, FORM, ADMIN+"/26").status_code == 409
    assert rows(app, "SELECT * FROM activities") == before


def test_T22_roster(app):
    c = client(app, "D4", "M1")
    with app.app_context():
        get_db().execute("UPDATE registrations SET registered_at='2026-12-25 10:00:00' WHERE student_id=4")
    for number, students in enumerate([range(1, 21), range(21, 31), range(21, 31)], start=1):
        r = c.get(f"{ADMIN}/26?page={number}")
        assert r.status_code == 200 and r.cache_control.no_store
        assert list(dict.fromkeys(re.findall(r"stu[0-9]{2}", r.text))) == [f"stu{i:02}" for i in students]
        assert "30 / 30" in r.text and ">28</" in r.text


@pytest.mark.parametrize("user,path", [("S01", STUDENT+"?status=x"), ("S01", STUDENT+"/26?from=x"),
                                       ("M1", ADMIN+"?status=x"), ("M1", ADMIN+"/26?page=0")])
def test_T23_filters(app, user, path):
    assert client(app, "L", user).get(path).status_code == 422


def test_T24_code(app):
    c = client(app, "D3", "M1")
    r = c.get(CODE)
    assert payload(r)["checkin_code"] == "021486" and r.cache_control.no_store
    load_snapshot(app, "D5")
    payload(client(app, user="M1").get(CODE), 409, "ACT08")
    load_snapshot(app, "D0")
    draft(app)
    payload(client(app, user="M1").get(CODE), 409, "ACT08")


def test_T25_cross_owner(app):
    c = client(app, "L", "M1")
    before = rows(app, "SELECT * FROM activities WHERE id=28")
    assert form(c, FORM, ADMIN+"/28").status_code == 404
    endpoint = SETTLE.replace("26", "28")
    payload(c.get(endpoint), 404, "RES01")
    payload(post(c, endpoint), 404, "RES01")
    assert rows(app, "SELECT * FROM activities WHERE id=28") == before
    assert scalar(app, "SELECT count(*) FROM point_records") == 1
