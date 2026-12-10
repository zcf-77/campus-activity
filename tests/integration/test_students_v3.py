from app.db import get_db
from tests.support import client, payload
from tests.integration.test_students_v2 import headers, ROOT, ROW


def test_college_limited_directory(app):
    c = client(app,"D1","M2")
    with app.app_context():
        get_db().execute("INSERT INTO grants(user_id,capability,scope,valid_from) VALUES(2,'college','法学院','2026-01-01')")
    assert c.get("/admin/students").status_code==200
    payload(c.post(ROOT,json=ROW,headers=headers()),403,"AUTH03")
    uid = payload(c.post(ROOT,json=dict(ROW,college="法学院",entry_year=2024),headers=headers()),201)["id"]
    assert payload(c.get(f"{ROOT}/{uid}"))["entry_year"]==2024
    payload(c.patch(f"{ROOT}/{uid}",json=dict(college="其他学院",version=1),headers=headers()),403,"AUTH03")
