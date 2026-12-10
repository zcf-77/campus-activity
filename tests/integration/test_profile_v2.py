from tests.conftest import PASSWORD
from io import BytesIO
from uuid import uuid4

from PIL import Image

from tests.support import TOKEN, client, payload

PROFILE = "/api/me/profile"
AVATAR = "/api/me/avatar"


def headers():
    return {"X-CSRF-Token": TOKEN, "Idempotency-Key": uuid4().hex}


def test_q015_profile_changes(app):
    c = client(app, "D1")
    assert "个人中心" in c.get("/me/profile").text
    for data in [{"role": "admin"}, {"email": "错误"}, {"hide_time_help": True}]:
        assert c.patch(PROFILE, json={"version": 1, **data}, headers=headers()).status_code in (400, 403, 422)
    data = {"mobile": "13800000001", "email": "s@example.org", "version": 1}
    payload(c.patch(PROFILE, json=data, headers=headers()),422,"USR02")
    data["current_password"]=PASSWORD
    assert payload(c.patch(PROFILE, json=data, headers=headers()))["version"] == 2
    payload(c.patch(PROFILE, json=data, headers=headers()), 409, "REV01")
    result = payload(c.patch(PROFILE, json={"mobile": "", "email": None, "version": 2, "current_password": PASSWORD}, headers=headers()))
    assert not result["mobile"] and not result["email"]


def test_q016_avatar_and_q017_preference(app):
    c = client(app, "D0", "M1")
    data = payload(c.patch(PROFILE, json={"version": 1, "hide_time_help": True}, headers=headers()))
    assert data["hide_time_help"]
    buf = BytesIO()
    Image.new("RGB", (160, 160), "blue").save(buf, "PNG")
    buf.seek(0)
    result = payload(c.post(AVATAR, data={"file": (buf, "x.png"), "version": "2"}, headers=headers()))
    assert result["version"] == 3 and c.get(AVATAR).mimetype.startswith("image/")
    other = client(app, user="M2")
    assert other.get(AVATAR).status_code == 404
    assert c.post(AVATAR, data={"file": (BytesIO(b"bad"), "x.png"), "version": "3"},
                  headers=headers()).status_code == 422
    assert c.get(AVATAR).status_code == 200
    payload(c.delete(AVATAR, json={"version": 3}, headers=headers()))
    assert c.get(AVATAR).status_code == 404
