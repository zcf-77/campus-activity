from tests.support import client, page


def test_settlement_filters_and_history(app):
    c = client(app, "D5", "M1")
    assert "56 分" in page(c, "/admin/settlements?status=pending&from_date=2026-12-26")
    assert "暂无待结算活动" in page(c, "/admin/settlements?to_date=2026-12-25")
    assert c.get("/admin/settlements?from_date=2026-12-26&to_date=2026-12-25").status_code == 422
    assert client(app, user="M2").get("/admin/settlements?activity_id=26").status_code == 404
    c = client(app, "D6", "M1")
    result = page(c, "/admin/settlements?status=settled&activity_id=26")
    assert "56 分" in result and 'data-testid="points-receipt"' in result
    assert 'data-testid="points-preview"' not in result
    assert client(app, user="S01").get("/admin/settlements").status_code == 403
