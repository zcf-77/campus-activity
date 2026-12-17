from app.db import transaction
from tests.conftest import TITLES, add_activity
from tests.support import client, page


def test_period_filters_and_conflict(app):
    c = client(app, "L")
    assert TITLES[26] in page(c, "/activities?period=today&location=综合楼")
    assert TITLES[26] not in page(c, "/activities?period=tomorrow")
    assert TITLES[26] not in page(c, "/activities?period=next_week")
    assert TITLES[26] not in page(c, "/activities?period=week&location=报告厅")
    assert TITLES[26] in page(c, "/activities?period=week")
    assert "讲座交流会" in page(c, "/activities/26?from=list&period=week&location=综合楼")
    assert c.get("/activities?period=invalid").status_code == 422


def test_due_drilldown(app):
    c = client(app, "D3")
    with app.app_context(), transaction() as db:
        add_activity(db, 28)
        db.execute("""INSERT INTO registrations(activity_id,student_id,registered_at)
                      VALUES (28,3,'2026-12-25 10:00:00')""")
        db.execute("UPDATE activities SET checkin_start='2026-12-26 14:10:00' WHERE id=28")
    assert "status=due" in page(c, "/home")
    html = page(c, "/me/registrations?status=due")
    assert TITLES[26] in html and TITLES[28] not in html
    assert TITLES[28] in page(c, "/me/registrations?status=active")


def test_my_status_and_specific_queue_target(app):
    c=client(app,"D3","S31")
    with app.app_context(), transaction() as db:
        db.execute("UPDATE activities SET wait_enabled=1")
        db.execute("""INSERT INTO waitlist(activity_id,student_id,joined_at,state)
                      VALUES(26,33,'2026-12-26 11:00:00','expired')""")
    path="/me/registrations?status=queue&activity_id=26"
    assert "候补已过期" in page(c,path)
    assert client(app,user="S32").get(path).status_code==404
    assert TITLES[26] in page(client(app,"D6","S30"),"/me/registrations?status=uncredited")
    assert TITLES[26] not in page(client(app),"/me/registrations?status=uncredited")
