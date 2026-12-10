from app.db import get_db
from tests.support import client,payload,post


def test_no_self_authorization(app):
    c=client(app,"D0","M1")
    with app.app_context():
        get_db().execute("INSERT INTO grants(user_id,capability,valid_from) VALUES(1,'system','2026-01-01')")
    assert c.get("/admin/admins").status_code==200
    payload(post(c,"/api/admin/grants",{"user_id":1,"capability":"school"}),403,"AUTH03")
    payload(post(c,"/api/admin/grants",{"user_id":2,"capability":"school"}))
