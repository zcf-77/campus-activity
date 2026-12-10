from tests.support import client, payload, post
from app.db import get_db


def test_system_units(app):
    c=client(app,'D0','M1')
    payload(c.get('/api/admin/units'),403,'AUTH03')
    with app.app_context():
        get_db().execute("INSERT INTO grants(user_id,capability,valid_from) VALUES(1,'system','2026-01-01')")
    assert c.get('/admin/units').status_code==200
    body={"kind":"department","name":"宣传处"}
    payload(post(c,"/api/admin/units",body))
    payload(post(c,"/api/admin/units",body),409,"REV01")
