from app.common.v2 import notify
from app.db import get_db
from app.inbox.reminders import scan
from tests.conftest import set_clock
from tests.support import client, payload, post, scalar

ROOT = "/api/me/messages"


def test_personal_unread_boundary(app):
    c = client(app, "D1")
    with app.app_context():
        db = get_db()
        first = notify(db, "system", "第一封", "详细内容", [3], "one")
        second = notify(db, "activity", "第二封", "活动说明", [3, 4], "two", activity_id=26)
    assert "第一封" in c.get("/me/messages").text
    assert payload(c.get(ROOT+"?kind=system"))["through_id"] == second
    url = f"{ROOT}/{first}"
    payload(client(app, user="S02").get(url), 404, "RES01")
    assert payload(c.get(url))["read_at"] is None
    before = payload(post(c, url+"/read"))
    set_clock(app, "26 11:35:00")
    assert payload(post(c, url+"/read"))["read_at"] == before["read_at"]
    with app.app_context():
        notify(get_db(), "campus", "第三封", "正文", [3], "three")
    result = payload(post(c, ROOT+"/read-all", {"through_id": second}))
    assert result["changed"] == result["unread_count"] == 1
    assert payload(client(app, user="S02").get(ROOT))["unread_count"] == 1


def test_reminders_recheck_boundaries(app):
    c = client(app, "D1", "M1")
    set_clock(app, "26 13:59:57")
    with app.app_context():
        assert scan() == 3
        set_clock(app, "26 14:00:00")
        scan()
        scan()
        set_clock(app, "27 16:00:00")
        scan()
        scan()
    assert payload(c.get(ROOT))["unread_count"] == 2
    assert scalar(app, "SELECT count(*) FROM notifications WHERE event_key NOT LIKE 'student-%'") == 2
    for channel in ("start","checkin"):
        assert scalar(app, f"SELECT count(*) FROM notifications WHERE event_key LIKE 'student-{channel}:%'") == 18
    assert app.test_cli_runner().invoke(args=["reminders", "--once"]).exit_code == 0
