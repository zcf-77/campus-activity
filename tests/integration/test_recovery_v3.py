from app.db import get_db
from tests.support import client,post,payload


def test_codes_single_use(app):
    c=client(app,'D0')
    with app.app_context():
        get_db().execute("UPDATE users SET mobile='13900000001' WHERE id=3")
    req={"identifier":"stu01","channel":"mobile"}
    payload(post(c,'/api/recovery/challenges',req))
    code=payload(c.get('/api/demo/inbox'))
    payload(post(c,'/api/recovery/challenges',req),422,'AUTH09')
    payload(client(app).get('/api/demo/inbox'),422,'AUTH09')
    result=payload(post(c,'/api/recovery/verify',code))
    payload(post(c,'/api/recovery/verify',code),422,'AUTH09')
    payload(post(c,'/api/recovery/reset',dict(result,new_password="ChangedPass123",confirm_password="ChangedPass123")))
