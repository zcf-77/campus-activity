from app.db import get_db
from tests.conftest import TITLES
from tests.support import client, page


def test_filters_and_latest_enrollment(app):
    c = client(app, "D1", "S02")
    path = "/me/registrations?status="
    assert TITLES[26] in page(c, path+"upcoming")
    assert TITLES[26] not in page(c, path+"running")
    with app.app_context(), get_db() as db:
        db.execute("UPDATE registrations SET withdrawn_at='2026-12-26 09:00:00' WHERE student_id=4")
    assert "本人已退出" in page(c, path+"cancelled")
    with app.app_context(), get_db() as db:
        db.execute("""INSERT INTO registrations(activity_id,student_id,registered_at)
                      VALUES (26,4,'2026-12-26 09:30:00')""")
    assert TITLES[26] not in page(c, path+"cancelled")
    assert page(c, path+"all").count('data-activity-id="26"') == 1
    assert 'data-attend="26"' in page(client(app, "D3"), path+"running")
