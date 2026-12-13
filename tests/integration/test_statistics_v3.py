from io import BytesIO

from openpyxl import load_workbook

from app.db import get_db
from tests.support import client, page, payload, post

URL = "/admin/statistics"
EXPORT = "/api/admin/statistics/export"


def download(c, **params):
    token = payload(post(c, EXPORT+"-preview", params))["preview_token"]
    response = post(c, EXPORT, dict(params, preview_token=token))
    assert response.status_code == 200
    return list(load_workbook(BytesIO(response.data)).active.values)


def test_statistics_scopes_and_deduplication(app):
    owner = client(app, "D6", "M1")
    outsider = client(app, user="M2")
    assert "93.5%" in page(owner, URL)
    assert download(owner)[-1][2:] == (31, 30, 29, "93.5%", 61, 0, 61)
    assert download(owner, from_date="2026-12-26")[-1][2:] == (30, 30, 28, "93.3%", 56, 0, 56)
    assert "暂无活动" in page(outsider, URL)
    payload(post(outsider, EXPORT+"-preview", {"activity_id":26}), 404, "RES01")
    with app.app_context():
        db = get_db()
        db.execute("UPDATE users SET college='甲学院' WHERE id=3")
        db.execute("UPDATE users SET college='乙学院' WHERE id=4")
        db.execute("INSERT INTO grants(user_id,capability,scope,valid_from) VALUES(2,'college','甲学院','2026-01-01')")
    text = page(outsider, URL)
    assert "甲学院" in text and "乙学院" not in text and "测试学生" not in text
    assert download(outsider)[-1][2:] == (2, 1, 2, "100.0%", 7, 0, 7)
    payload(post(outsider, EXPORT+"-preview", {"college":"乙学院"}), 404, "RES01")
    token = payload(post(outsider, EXPORT+"-preview"))["preview_token"]
    with app.app_context():
        get_db().execute("INSERT INTO grants(user_id,capability,valid_from) VALUES(2,'school','2026-01-01')")
    payload(post(outsider, EXPORT, {"preview_token":token}), 409, "REV02")
    assert download(outsider, college="乙学院")[-1][2:] == (1, 1, 1, "100.0%", 2, 0, 2)
