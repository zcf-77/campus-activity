import pytest

from app.auth.passwords import validate_password
from app.common.errors import BusinessError
from app.db import get_db
from tests.acceptance.account_checks import guest, profile
from tests.conftest import PASSWORD
from tests.support import client, post, payload


@pytest.mark.parametrize("password", [
    "Ice7!fr", "lower782", "abcdefgh", "Qwerty!2026", "Passw0rd7", "password!65",
    "Cloud!12345", "Room!76543", "FishFishFish", "Apple!!!!9", "a"*64, " "*16,
    "Zebra!00123", "甲乙初冬灯火雪夜风吹窗外梅花来", "Paper!student7",
])
def test_bad_passwords(password):
    with pytest.raises(BusinessError) as caught:
        validate_password(password, password, dict(profile(),account="00123",name="甲乙",email="student@example.org"))
    assert caught.value.code=="USR02"


@pytest.mark.parametrize("password", ["Wind78!s", "夏日的操场旁有一棵绿意盎然的树", "my garden is in bloom"])
def test_good_passwords(password):
    validate_password(password,password,{})


def test_all_entry_points_reject_weak_password(app):
    c=client(app,"D0")
    weak="Summer!12345"
    reset=dict(new_password=weak,confirm_password=weak)
    payload(post(guest(app),"/api/auth/register",dict(profile(),password=weak,confirm=weak)),422,"USR02")
    payload(post(c,"/api/me/password",dict(reset,current_password=PASSWORD)),422,"USR02")
    with app.app_context():
        get_db().execute("UPDATE users SET mobile='13900000001' WHERE id=3")
    payload(post(c,"/api/recovery/challenges",dict(identifier="stu01",channel="mobile")))
    code=payload(c.get("/api/demo/inbox"))
    token=payload(post(c,"/api/recovery/verify",code))
    payload(post(c,"/api/recovery/reset",dict(token,**reset)),422,"USR02")
    payload(post(c,"/api/recovery/reset",dict(token,new_password=PASSWORD,confirm_password=PASSWORD)),422,"USR02")
    new="Slate7!B"
    payload(post(c,"/api/recovery/reset",dict(token,new_password=new,confirm_password=new)))
