from tests.support import TOKEN, post, payload
from tests.conftest import load_snapshot


def test_signup_v3(app):
    load_snapshot(app,"D0")
    c=app.test_client()
    with c.session_transaction() as s:
        s["csrf_token"]=TOKEN
    assert c.get("/register").status_code==200
    body=dict(identity="student",identifier="00123",name="学生",college="甲院",major="甲专业",entry_year=2025,
              class_name="一班",mobile="13900000009",email="a@example.org",password="River!Beacon76",confirm="River!Beacon76")
    assert payload(post(c,"/api/auth/register",body),201)["login_hint"]=="00123"
    payload(post(c,"/api/auth/register",body),409,"USR03")
    payload(post(c,"/api/auth/register",dict(body,grants=["system"])),400,"REQ01")
