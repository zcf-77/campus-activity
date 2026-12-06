from app.db import get_db
from tests.conftest import TITLES
from tests.support import client, page


def test_catalog_filter_and_dates(app):
    c = client(app, "L")
    result = page(c, "/activities?status=open&date=2026-12-26&page=99")
    assert [key for key in TITLES if TITLES[key] in result] == [26, 28]
    assert TITLES[26] not in page(c, "/activities?date=2026-12-25")
    assert TITLES[26] in page(c, "/activities?q=%20" + TITLES[26] + "%20")
    assert c.get("/activities?date=2026-02-29").status_code == 422
    with app.app_context(), get_db() as db:
        db.execute("UPDATE activities SET end_at='2026-12-27 00:00:00' WHERE id=26")
    assert TITLES[26] not in page(c, "/activities?date=2026-12-27")


def test_home_joined_and_public_content(app):
    c = client(app, "D3")
    home = page(c, "/home")
    assert TITLES[26] in home and "立即签到" in home and "021486" not in home
    assert "立即签到" not in page(client(app, user="S31"), "/home")
    c = client(app, "L")
    home = page(c, "/home")
    assert TITLES[29] not in home
    assert home.count(TITLES[26]) == 1
    assert TITLES[27] in home and TITLES[27] not in home.split('精选活动')[-1]
