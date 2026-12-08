from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from tests.conftest import set_clock
from tests.support import CHECK, REG, SETTLE, TOKEN, VALID, client, payload, post, scalar

MANUAL = "/api/admin/activities/26/checkins"


def manual(app, sid):
    rid = scalar(app, "SELECT id FROM registrations WHERE activity_id=26 AND student_id=?", (sid,))
    return {"registration_id": rid, "reason": "现场核验"}


def concurrent(first, second):
    gate = Barrier(2)

    def run(call):
        gate.wait(timeout=5)
        return call()

    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(run, [first, second]))


def test_arrival_race(app):
    c = client(app, "D3")
    manager = client(app, user="M1")
    args = manual(app, 3)
    student, admin = concurrent(lambda: post(c, CHECK, VALID), lambda: post(manager, MANUAL, args))
    assert student.status_code in (200, 201) and admin.status_code == 200
    assert student.json["data"]["method"] == admin.json["data"]["method"]
    assert scalar(app, "SELECT COUNT(*) FROM checkins") == 1
    assert scalar(app, "SELECT COUNT(*) FROM recipients WHERE user_id=3") == 1


def test_manual_invalidates_settlement(app):
    manager = client(app, "D5", "M1")
    token = payload(manager.get(SETTLE))["preview_token"]
    payload(post(manager, MANUAL, manual(app, 31)))
    payload(post(manager, SETTLE, {"preview_token": token}), 409, "REV02")
    assert scalar(app, "SELECT COUNT(*) FROM point_records") == 0
    data = payload(post(manager, SETTLE))
    assert (data["manual"], data["onsite"], data["total"]) == (1, 28, 58)
    assert scalar(app, "SELECT COUNT(*) FROM notifications WHERE event_key LIKE 'credit:%'") == 29
    assert scalar(app, "SELECT COUNT(*) FROM recipients WHERE user_id=32") == 0


def test_manual_settle_race(app):
    manager = client(app, "D5", "M1")
    other = client(app, user="M1")
    token = payload(manager.get(SETTLE))["preview_token"]
    args = manual(app, 31)
    credit, arrival = concurrent(lambda: post(manager, SETTLE, dict(preview_token=token)),
                                 lambda: post(other, MANUAL, args))
    if credit.status_code == 200:
        payload(arrival, 409, "CHK06")
        expected = 28
    else:
        payload(credit, 409, "REV02")
        payload(arrival)
        payload(post(manager, SETTLE))
        expected = 29
    assert scalar(app, "SELECT COUNT(*) FROM checkins") == expected
    assert scalar(app, "SELECT COUNT(*) FROM point_records") == expected
    assert scalar(app, "SELECT SUM(amount) FROM point_records") == 2 * expected


def test_receipt_and_expiry(app):
    c = client(app, "D1")
    path = REG.replace("registrations", "registration-preview")
    token = payload(post(c, path))["preview_token"]
    stamp = app.config["CLOCK"]()
    from datetime import datetime, timedelta
    app.config["CLOCK"] = lambda: str(datetime.fromisoformat(stamp) + timedelta(minutes=10))
    payload(post(c, REG, dict(preview_token=token)), 409, "REV02")
    data = {"preview_token": payload(post(c, path))["preview_token"]}
    headers = {"X-CSRF-Token": TOKEN, "Idempotency-Key": "receipt-test"}
    first = payload(c.post(REG, json=data, headers=headers), 201)
    set_clock(app, "26 13:59:59")
    assert payload(c.post(REG, json=data, headers=headers))["replayed"]
    payload(c.post(REG, json=dict(data, confirmed=True), headers=headers), 409, "REQ05")
    receipt = "/api/me/receipts/receipt-test"
    assert payload(c.get(receipt))["registration_id"] == first["registration_id"]
    payload(client(app, user="S02").get(receipt), 404, "RES01")
