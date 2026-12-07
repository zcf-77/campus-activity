from app.db import get_db
from tests.conftest import add_activity
from tests.support import REG, client, payload, post, scalar


def test_conflict_and_new_batch(app):
    c = client(app, "D1")
    first = payload(post(c, REG), 201)["registration_id"]
    with app.app_context():
        add_activity(get_db(), 27)
    url = "/api/activities/27/"
    state = payload(post(c, url+"registration-preview"))
    assert state["conflicts"][0]["id"] == 26
    args = {"preview_token": state["preview_token"]}
    payload(post(c, url+"registrations", args), 409, "REG04")
    leave = REG+f"/{first}/withdraw"
    payload(post(c, leave))
    payload(post(c, url+"registrations", dict(args, confirmed=True)), 409, "REV02")
    second = payload(post(c, REG), 201)["registration_id"]
    assert first != second
    payload(post(c, leave), 409, "REG05")
    assert scalar(app, "SELECT COUNT(*) FROM registrations WHERE withdrawn_at IS NULL") == 19
    assert scalar(app, "SELECT COUNT(*) FROM recipients WHERE user_id=3") == 3
