from app.db import get_db
from tests.conftest import PASSWORD
from tests.support import client, payload, post


def test_q006_change_revokes_old_sessions(app):
    c = client(app, "D0")
    other = client(app)
    for n in (11, 65, 12):
        password = "Kite8!Fern74" if n == 12 else "m" * n
        r = post(c, "/api/me/password", dict(current_password=PASSWORD, new_password=password,
                                              confirm_password=password))
        if n == 12:
            assert payload(r)["login_required"]
        else:
            payload(r, 422, "USR02")
    assert other.get("/me/points").location == "/login"


def test_q007_disabled_account(app):
    c = client(app, "D0")
    with app.app_context():
        get_db().execute("UPDATE users SET enabled=0 WHERE id=3")
    assert c.get("/me/points").location == "/login"
