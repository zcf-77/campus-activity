from app.db import get_db
from tests.support import client, page, payload, post


def test_single_event_delegation(app):
    c = client(app, "D3", "M2")
    path = "/api/admin/activities/26"
    with app.app_context():
        get_db().execute("INSERT INTO collaborators VALUES(26,2,'roster','2026-12-27 12:00:00')")
    text = page(c, "/admin/attendance?activity_id=26")
    assert "测试学生01" in text
    assert "data-export-roster" not in text and "data-manual=" not in text
    assert c.get(path+"/code").status_code == 404
    assert post(c, path+"/export-preview", {"type": "roster"}).status_code == 404
    with app.app_context():
        get_db().execute("UPDATE collaborators SET task='checkin'")
    assert payload(c.get(path+"/code"))["checkin_code"] == "021486"
    assert "data-manual=" not in page(c, "/admin/attendance?activity_id=26")
    payload(post(c, path+"/checkins", {"registration_id":1,"reason":"已到场"}), 403, "AUTH03")
    assert "members" not in payload(c.get(path+"/attendance?full_screen=1"))
    with app.app_context():
        get_db().execute("UPDATE collaborators SET expires_at='2026-12-26 14:08:00'")
    assert c.get(path+"/attendance").status_code == 404
