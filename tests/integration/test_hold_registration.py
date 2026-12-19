from concurrent.futures import ThreadPoolExecutor

from tests.conftest import set_clock
from tests.integration.test_queue_v3 import LIST, PREVIEW, full, quit_one
from tests.support import REG, client, payload, post, scalar


def hold_with_extra_seat(app):
    owner, first, second = full(app)
    wid = payload(post(first, LIST))["id"]
    quit_one(app, owner)
    rid = scalar(app, "SELECT id FROM registrations WHERE student_id=4 AND activity_id=26")
    payload(post(client(app, user="S02"), f"{REG}/{rid}/withdraw"))
    return first, second, wid


def test_regular_booking_consumes_own_hold(app):
    first, second, wid = hold_with_extra_seat(app)
    receipt = payload(post(first, REG), 201)
    assert receipt["remaining"] == 1
    row = payload(first.get(LIST+"/me"))
    assert row["state"] == "confirmed" and row["registration_id"] == receipt["registration_id"]
    assert payload(post(second, REG), 201)["remaining"] == 0
    assert payload(post(first, f"{LIST}/{wid}/confirm"))["registration_id"] == receipt["registration_id"]


def test_expired_hold_invalidates_regular_preview(app):
    first, second, _ = hold_with_extra_seat(app)
    set_clock(app, "26 11:14:59")
    token = payload(post(first, PREVIEW))["preview_token"]
    set_clock(app, "26 11:15:00")
    payload(post(first, REG, {"preview_token": token}), 409, "REV02")
    assert payload(first.get(LIST+"/me"))["state"] == "expired"
    assert payload(post(second, REG), 201)["remaining"] == 1
    payload(post(first, REG), 201)


def test_regular_and_queue_confirm_only_book_once(app):
    first, second, wid = hold_with_extra_seat(app)
    other = client(app, user="S31")
    regular = payload(post(first, PREVIEW))["preview_token"]
    confirm = payload(post(other, PREVIEW, {"wait_id":wid}))["preview_token"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(post, first, REG, {"preview_token": regular})
        b = pool.submit(post, other, f"{LIST}/{wid}/confirm", {"preview_token": confirm})
        results = [a.result(), b.result()]
    assert sorted(r.status_code for r in results) == [200, 201]
    assert len({r.json["data"]["registration_id"] for r in results}) == 1
    assert payload(first.get(LIST+"/me"))["state"] == "confirmed"
    assert payload(post(second, REG), 201)["remaining"] == 0
