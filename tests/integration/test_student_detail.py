from app.db import get_db
from tests.support import page, client


def test_change_exit_and_cancelled_visibility(app):
    c = client(app, "D2")
    with app.app_context(), get_db() as db:
        db.execute("UPDATE activities SET reg_end='2026-12-26 11:00:00' WHERE id=26")
    assert "data-withdraw=" not in page(c, "/activities/26")
    with app.app_context(), get_db() as db:
        db.execute("UPDATE registrations SET change_exit=1 WHERE student_id=3 AND activity_id=26")
    assert 'data-closed="1"' in page(c, "/activities/26")
    with app.app_context(), get_db() as db:
        db.execute("""UPDATE activities SET status='cancelled', cancelled_at='2026-12-26 11:30:00',
                      cancel_reason='场地关闭',checkin_code=NULL WHERE id=26""")
    html = page(c, "/activities/26")
    assert "场地关闭" in html and "data-withdraw=" not in html and "data-register=" not in html
    assert client(app, user="S32").get("/activities/26").status_code == 404
