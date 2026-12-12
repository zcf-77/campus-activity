from io import BytesIO

from PIL import Image

from tests.conftest import set_clock
from tests.support import TOKEN, client, page, payload, post, scalar

PATH = "/api/me/participation-tickets"


def test_makeup_request_window_and_manual(app):
    c = client(app, "D5", "S29")
    rid = scalar(app, "SELECT id FROM registrations WHERE student_id=31")
    data = {"kind":"makeup", "registration_id":rid, "reason":"现场无网络"}
    set_clock(app, "26 14:29:59")
    payload(post(c, PATH, data), 409, "CHK06")
    set_clock(app, "27 16:00:00")
    payload(post(c, PATH, data), 409, "CHK06")
    set_clock(app, "26 14:30:00")
    assert "申请补签" in page(c, "/me/registrations")
    tid = payload(post(c, PATH, data))["ticket_id"]
    payload(post(c, PATH, data), 409, "TKT01")
    manager = client(app, user="M1")
    payload(post(manager, "/api/admin/activities/26/checkins", dict(registration_id=rid,reason="已核实")))
    assert scalar(app, "SELECT ticket_id FROM checkins WHERE registration_id=?", (rid,)) == tid
    assert scalar(app, "SELECT state FROM tickets WHERE id=?", (tid,)) == "approved"
    assert scalar(app, "SELECT COUNT(*) FROM checkins") == 29


def test_makeup_evidence_and_double_submit(app):
    c = client(app, "D4", "S29")
    rid = scalar(app, "SELECT id FROM registrations WHERE student_id=31")
    image = BytesIO()
    Image.new("RGB", (3, 3), "white").save(image, "PNG")
    def send(raw):
        return c.post(PATH, data=dict(kind="makeup", registration_id=str(rid), reason="现场照片",
                                      evidence=(BytesIO(raw), "scene.png")),
                      headers={"X-CSRF-Token": TOKEN, "Idempotency-Key": "upload-test"})
    payload(send(b"invalid"), 422, "FILE02")
    tid = payload(send(image.getvalue()))["ticket_id"]
    assert payload(send(image.getvalue()))["ticket_id"] == tid
    url = f"/api/me/tickets/{tid}/media"
    assert c.get(url).data.startswith(b"\xff\xd8")
    assert client(app, user="S30").get(url).status_code in (403, 404)
    assert scalar(app, "SELECT count(*) FROM tickets") == 1
