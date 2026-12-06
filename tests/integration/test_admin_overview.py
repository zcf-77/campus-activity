from tests.support import client, page


def test_owner_dashboard_and_filters(app):
    c = client(app, "L", "M1")
    home = page(c, "/admin")
    assert "待办事项" in home and "阅读沙龙" in home and "校友分享会" not in home
    listed = page(c, "/admin/activities?status=published")
    assert "社区服务" in listed and "志愿服务培训" in listed and "阅读沙龙" not in listed
    full = page(c, "/admin/activities?full=1&date=2026-12-26")
    assert "讲座交流会" in full and "志愿服务培训" not in full
    assert c.get("/admin/activities?date=2026-02-30").status_code == 422
    assert client(app, user="S01").get("/admin").status_code == 403
