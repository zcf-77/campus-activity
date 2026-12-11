from app.activities.scope import eligible
from app.db import get_db
from tests.support import ADMIN, FORM, TOKEN, client, payload, post, scalar


def test_form_autosave_and_ranges(app):
    c = client(app, "D0", "M1")
    path = "/api/admin/activities"
    data = {"title":"讲座", "action":"save", "scopes":[{"college":"甲院"}], "wait_enabled":"1"}
    first = payload(post(c, path+"/drafts", data))
    aid = first["activity_id"]
    assert c.get(f"{ADMIN}/{aid}/edit").status_code == 200
    data.update(version=1, location="东楼")
    response = c.patch(f"{path}/{aid}/revision", json=data,
                       headers={"X-CSRF-Token": TOKEN, "Idempotency-Key":"draft-edit"})
    assert payload(response)["version"] == 2
    assert scalar(app,"SELECT COUNT(*) FROM activities") == 1
    with app.app_context():
        db = get_db()
        db.execute("UPDATE users SET college='甲院' WHERE id=3")
        assert eligible(db, aid, 3)
        assert not eligible(db, aid, 4)


def test_private_revision(app):
    c = client(app, "D1", "M1")
    data = {"version":"1", "revision":"0", "location":"南楼", "action":"update"}
    headers = {"X-CSRF-Token":TOKEN,"Idempotency-Key":"private"}
    result = c.patch("/api/admin/activities/26/revision",json=data,headers=headers)
    assert payload(result)["version"] == 1
    assert "南楼" in c.get(ADMIN+"/26/edit").text
    assert scalar(app,"SELECT location FROM activities") != "南楼"

def test_shrink_to_full_sends_once(app):
    from tests.integration.test_admin_edit import edit_values
    c = client(app, "D1", "M1")
    values = dict(edit_values(app), capacity="18")
    preview = payload(post(c, "/api/admin/activities/preview", dict(values, activity_id=26)))
    response = c.post(ADMIN+"/26", data=dict(values, csrf_token=TOKEN, request_key="shrink",
                                               preview_token=preview["preview_token"]))
    assert response.status_code == 303
    assert scalar(app, "SELECT COUNT(*) FROM notifications WHERE event_key='full:26'") == 1
