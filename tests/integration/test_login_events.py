from tests.conftest import PASSWORD, set_clock
from tests.support import payload,post,scalar
from tests.acceptance.account_checks import guest, profile, login
from tests.integration.test_account_boundaries import accounts
from app.db import get_db


def test_login_event_tracks_actual_outcome(app):
    c=accounts(app)
    with app.app_context():
        get_db().execute("UPDATE users SET enabled=0 WHERE id=4")
    payload(login(guest(app),"stu02",PASSWORD),403,"AUTH06")
    assert scalar(app,"SELECT result FROM login_events WHERE user_id=4")=="disabled"
    first=payload(post(c,"/api/admin/students/3/reset-password",{"version":1}))
    password=first["temporary_password"]
    payload(login(guest(app),"stu01",password))
    payload(login(guest(app),"stu01",password),403,"AUTH07")
    set_clock(app,"25 08:00:00")
    payload(login(guest(app),"stu01",password),403,"AUTH06")
    assert scalar(app,"SELECT group_concat(result) FROM (SELECT result FROM login_events WHERE user_id=3 ORDER BY id)")=="ok,claimed,expired"


def test_unicode_and_alias_retry(app):
    accounts(app)
    d=dict(profile(),email="École@example.org")
    payload(post(guest(app),"/api/auth/register",d),201)
    payload(login(guest(app),d["email"],d["password"]))
    with app.app_context():
        get_db().execute("DELETE FROM identifiers")
    payload(login(guest(app),d["email"].lower(),d["password"]))
    aliases=[d["identifier"],d["email"],d["mobile"]]
    for i in range(5):
        payload(login(guest(app),aliases[i%3],"wrong"),422,"AUTH02")
    limited=login(guest(app),d["mobile"],d["password"])
    payload(limited,429,"AUTH08")
    assert limited.json["errors"]["retry_in"]==900
    set_clock(app,"24 08:15:00")
    payload(login(guest(app),d["identifier"],d["password"]))
