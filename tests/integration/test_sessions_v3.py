from tests.support import TOKEN,post,payload,client
from tests.conftest import PASSWORD
from app.db import get_db


def test_multi_login(app):
    c=client(app,'D0')
    with app.app_context():
        get_db().execute("UPDATE users SET email='hello@example.com' WHERE id=3")
    c.post("/logout",data={"csrf_token":TOKEN})
    with c.session_transaction() as s:
        s['csrf_token']=TOKEN
    result=payload(post(c,'/api/auth/login',dict(identifier='Hello@example.com',password=PASSWORD)))
    assert result['next']=='/home'
    assert payload(c.get('/api/me/sessions'))['devices'][0]['current']
