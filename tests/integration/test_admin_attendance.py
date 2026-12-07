from tests.support import client, page


def test_attendance_switch_and_projection(app):
    c = client(app, "D3", "M1")
    assert "有效报名共 30 人次" in page(c, "/admin/attendance")
    assert 'id="display-dialog"' in page(c, "/admin/attendance?activity_id=26")
    assert "021486" not in page(c, "/admin/attendance?activity_id=26")
    assert "测试学生01" in page(c, "/admin/attendance?activity_id=26&q=01")
    stats = c.get("/api/admin/activities/26/attendance?full_screen=1").get_json()["data"]
    assert stats["registered"] == 30 and stats["checked"] == 0
    assert "members" not in stats and "checkin_code" not in stats
    other = client(app, user="M2")
    assert other.get("/admin/attendance?activity_id=26").status_code == 404
    assert other.get("/api/admin/activities/26/attendance").status_code == 404


def test_attendance_person_filter_excludes_absent(app):
    c = client(app, "D4", "M1")
    prefix = "/admin/attendance?activity_id=26"
    assert "共 28 条" in page(c, prefix + "&state=present")
    assert "共 2 条" in page(c, prefix + "&state=absent")
    assert "display-dialog" not in page(c, prefix)
    assert c.get(prefix + "&state=all").status_code == 422
