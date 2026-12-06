from io import BytesIO
from uuid import uuid4

from openpyxl import Workbook

from app.db import get_db
from app.students.sheet import TITLES
from tests.support import TOKEN, client, payload, scalar

ROOT = "/api/admin/students"
ROW = dict(student_no="00007", name="新同学", college="学院", major="专业", class_name="班级")


def headers():
    return {"X-CSRF-Token": TOKEN, "Idempotency-Key": uuid4().hex}


def admin(app):
    c = client(app, "D1", "M1")
    with app.app_context():
        get_db().execute("INSERT INTO admin_grants VALUES (1,'student_manage','2026-12-01 00:00:00')")
    return c


def test_student_edit_reset_and_disable(app):
    c = admin(app)
    assert c.get("/admin/students").status_code == 200
    row = payload(c.post(ROOT, json=ROW, headers=headers()), 201)
    path = ROOT + "/" + str(row["id"])
    assert row["account"] == "00007"
    payload(c.patch(path, json={"version": 1, "student_no": "1"}, headers=headers()), 422, "USR01")
    student = app.test_client()
    student.get("/login")
    with student.session_transaction() as session:
        token = session["csrf_token"]
    response = student.post("/login", data={"account": "00007", "password": row["temporary_password"],
                                            "csrf_token": token})
    assert response.location == "/login"
    assert "设置新密码" in student.get("/login").text
    assert student.get("/me/points").location == "/login"
    reset = payload(c.post(path + "/reset-password", json={"version": 1}, headers=headers()))
    assert reset["temporary_password"] != row["temporary_password"]
    assert "设置新密码" not in student.get("/login").text
    data = {"version": reset["version"], "enabled": False}
    check = payload(c.post(path+"/status-preview", json=data, headers=headers()))
    data["preview_token"] = check["preview_token"]
    assert not payload(c.post(path+"/status", json=data, headers=headers()))["enabled"]
    with app.app_context():
        get_db().execute("DELETE FROM admin_grants")
    payload(c.get(path), 403, "AUTH03")


def test_sheet_validation_and_confirmation(app):
    c = admin(app)
    assert c.get(ROOT+"/template").status_code == 200

    def file(rows):
        book = Workbook()
        book.active.append(TITLES)
        for row in rows:
            book.active.append(list(row.values()))
        data = BytesIO()
        book.save(data)
        return data.getvalue()

    def upload(raw, token=None):
        data = {"file": (BytesIO(raw), "students.xlsx")}
        if token:
            data["preview_token"] = token
        return c.post(ROOT+("/import" if token else "/import-preview"), data=data, headers=headers())

    payload(upload(file([ROW, ROW])), 422, "USR04")
    payload(upload(file([{**ROW, "name": "=B1"}])), 422, "USR04")
    raw = file([ROW])
    preview = payload(upload(raw))
    assert preview["count"] == 1
    payload(upload(file([{**ROW, "name": "乙"}]), preview["preview_token"]), 409, "REV02")
    assert not scalar(app, "SELECT count(*) FROM users WHERE student_no='00007'")
    result = payload(upload(raw, preview["preview_token"]), 201)
    assert result["created_count"] == 1 and len(result["credentials"]) == 1
