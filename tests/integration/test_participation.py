"""T26–T51 名额、签到、结算和跨表核账。"""
import pytest

from app.db import get_db
from tests.conftest import TITLES, add_activity, load_snapshot, set_clock
from tests.support import (ADMIN, CHECK, CODE, REG, SETTLE, STUDENT, VALID, client,
                           page, payload, post, race, rows, scalar)

REG_COUNT = "SELECT count(*) FROM registrations WHERE activity_id=26"
CHECK_COUNT = "SELECT count(*) FROM checkins"
HISTORY = "/me/registrations"
POINTS = "/me/points"


def test_T26_signup(app):
    c = client(app, "D1")
    page(c, STUDENT+"/26")
    data = payload(post(c, REG), 201)
    assert data["remaining"] == 11 and data["replayed"] is False
    assert scalar(app, REG_COUNT) == 19
    assert "已报名" in page(c, STUDENT+"/26")


@pytest.mark.parametrize("time,error", [("08:59:59", True), ("09:00:00", False)])
def test_T27_open(app, time, error):
    c = client(app, "D0")
    with app.app_context():
        add_activity(get_db())
    set_clock(app, "24 "+time)
    if error:
        payload(post(c, REG), 409, "REG01")
        assert scalar(app, REG_COUNT) == 0
    else:
        assert payload(post(c, REG), 201)["remaining"] == 29


@pytest.mark.parametrize("time,error", [("11:59:59", False), ("12:00:00", True)])
def test_T28_close(app, time, error):
    c = client(app, "D1")
    set_clock(app, "26 "+time)
    if error:
        payload(post(c, REG), 409, "REG02")
        assert scalar(app, REG_COUNT) == 18
    else:
        assert payload(post(c, REG), 201)["remaining"] == 11


def test_T29_full(app):
    c = client(app, "D3", "S31")
    set_clock(app, "26 11:00:00")
    payload(post(c, REG), 409, "REG03")
    data = payload(post(client(app), REG))
    assert data["replayed"] is True and data["remaining"] == 0
    assert data["registration_id"] == scalar(app, "SELECT id FROM registrations WHERE student_id=3")


def test_T30_last_seat(app):
    load_snapshot(app, "D2")
    winner, other = race(app, ["S30", "S31"], REG)
    assert payload(winner, 201)["remaining"] == 0
    payload(other, 409, "REG03")
    assert scalar(app, REG_COUNT) == 30
    assert scalar(app, REG_COUNT+" AND student_id IN (32,33)") == 1


def test_T31_same_student(app):
    load_snapshot(app, "D1")
    replay, created = race(app, ["S01", "S01"], REG)
    first = payload(created, 201)
    set_clock(app, "26 12:00:00")
    assert payload(replay) == payload(post(client(app), REG)) == {**first, "replayed": True}
    assert scalar(app, REG_COUNT) == 19


def test_T32_history(app):
    c = client(app, "D6")
    html = page(c, HISTORY)
    assert html.index(TITLES[26]) < html.index(TITLES[25])
    assert 'class="back" href="/me/registrations"' in page(c, STUDENT+"/26?from=registrations")


def test_T33_empty(app):
    c = client(app, "D6", "S32")
    history, points = page(c, HISTORY), page(c, POINTS)
    assert all(title not in history+points for title in TITLES.values())
    assert "暂无积分记录" in points and 'data-testid="points-total">0<' in points


def test_T34_arrival(app):
    c = client(app, "D3")
    receipt = payload(post(c, CHECK, VALID), 201)
    assert receipt["checked_at"] == "2026-12-26 14:08:00" and receipt["replayed"] is False
    assert scalar(app, CHECK_COUNT) == 1
    assert "14:08" in page(c, STUDENT+"/26")
    assert "已签到" in page(c, HISTORY)
    assert "14:08" in page(client(app, user="M1"), ADMIN+"/26")


def test_T35_unregistered(app):
    payload(post(client(app, "D3", "S31"), CHECK, VALID), 409, "CHK01")
    assert scalar(app, CHECK_COUNT) == 0


@pytest.mark.parametrize("time,code", [("13:59:59", "CHK02"), ("14:00:00", None),
                                        ("14:29:59", None), ("14:30:00", "CHK03")])
def test_T36_T37_arrival_window(app, time, code):
    c = client(app, "D3")
    set_clock(app, "26 "+time)
    if code:
        payload(post(c, CHECK, VALID), 409, code)
        assert scalar(app, CHECK_COUNT) == 0
        if code == "CHK03":
            assert "未签到" in page(c, HISTORY)
    else:
        assert payload(post(c, CHECK, VALID), 201)["checked_at"].endswith(time)


@pytest.mark.parametrize("value", [None, "21486", "0021486", "0A1486", 214861])
def test_T38_invalid_code(app, value):
    data = {} if value is None else {"checkin_code": value}
    r = post(client(app, "D3"), CHECK, data)
    payload(r, 422, "CHK04")
    assert "checkin_code" in r.json["errors"]
    assert scalar(app, CHECK_COUNT) == 0


def test_T39_another_event(app):
    c = client(app, "D3")
    with app.app_context():
        add_activity(get_db(), 27)
    payload(post(c, CHECK, {"checkin_code": "021485"}), 422, "CHK05")
    assert scalar(app, CHECK_COUNT) == 0
    payload(post(c, CHECK, VALID), 201)
    assert scalar(app, "SELECT activity_id FROM registrations r JOIN checkins c ON r.id=c.registration_id") == 26


def test_T40_replay(app):
    data = payload(post(client(app, "D4"), CHECK, VALID))
    assert data["replayed"] is True and data["checked_at"] == "2026-12-26 14:08:00"
    assert scalar(app, CHECK_COUNT) == 28


def test_T41_concurrent_arrivals(app):
    load_snapshot(app, "D3")
    replay, created = race(app, ["S01", "S01"], CHECK, VALID)
    assert payload(replay) == {**payload(created, 201), "replayed": True}
    assert scalar(app, CHECK_COUNT) == 1


def test_T42_early_display(app):
    c = client(app, "D3", "M1")
    set_clock(app, "26 13:50:00")
    assert payload(c.get(CODE))["checkin_code"] == "021486"
    payload(post(client(app), CHECK, VALID), 409, "CHK02")


@pytest.mark.parametrize("snapshot,error", [("D0", "SET01"), ("D5", "SET02")])
def test_T43_T44_blocked(app, snapshot, error):
    c = client(app, snapshot, "M1")
    if snapshot == "D0":
        with app.app_context():
            add_activity(get_db(), draft=True)
    else:
        set_clock(app, "26 15:59:59")
    for result in [c.get(SETTLE), post(c, SETTLE)]:
        payload(result, 409, error)
    assert scalar(app, "SELECT count(*) FROM point_records") == 0
    assert scalar(app, "SELECT settled_at FROM activities") is None


def verify_total(app):
    ledger = rows(app, """
        SELECT r.student_id, amount, credited_at, settled_at FROM point_records p
        JOIN checkins c ON p.checkin_id=c.id
        JOIN registrations r ON c.registration_id=r.id
        JOIN activities a ON r.activity_id=a.id
        WHERE a.id=26 AND a.status='settled'
    """)
    assert len(ledger) == 28 and {r["student_id"] for r in ledger} == set(range(3, 31))
    assert all(r["amount"] == 2 and r["credited_at"] == r["settled_at"] for r in ledger)
    assert sum(r["amount"] for r in ledger) == 56


def test_T45_preview(app):
    c = client(app, "D5", "M1")
    data = payload(c.get(SETTLE))
    assert (data["count"], data["points"], data["total"]) == (28, 2, 56)
    assert data["status"] == "published" and data["settled_at"] is None
    assert sorted((m["account"], m["name"], m["checked_at"], m["amount"]) for m in data["members"]) == [
        (f"stu{i:02}", f"测试学生{i:02}", f"2026-12-26 14:08:{i-1:02}", 2) for i in range(1, 29)
    ]
    assert scalar(app, "SELECT count(*) FROM point_records") == 0


def test_T46_credit(app):
    c = client(app, "D5", "M1")
    data = payload(post(c, SETTLE))
    assert data["status"] == "settled" and data["replayed"] is False
    assert "已结算" in page(c, ADMIN+"/26")
    assert payload(c.get(SETTLE))["total"] == 56
    verify_total(app)


def test_T47_replay(app):
    data = payload(post(client(app, "D6", "M1"), SETTLE))
    assert data["replayed"] is True and data["settled_at"] == "2026-12-27 16:05:00"
    verify_total(app)
    assert scalar(app, "SELECT SUM(amount) FROM point_records") == 61


def test_T48_concurrent_settlement(app):
    load_snapshot(app, "D5")
    data = [payload(r) for r in race(app, ["M1", "M1"], SETTLE)]
    assert {d["replayed"] for d in data} == {True, False}
    assert all(d["total"] == 56 for d in data)
    verify_total(app)


def test_T49_zero(app):
    c = client(app, "D7", "M1")
    url = SETTLE.replace("26", "27")
    for r in (c.get(url), post(c, url)):
        data = payload(r)
        assert data["members"] == [] and data["count"] == data["total"] == 0
    assert data["status"] == "settled" and data["settled_at"] == "2026-12-27 16:00:00"
    assert scalar(app, "SELECT count(*) FROM point_records") == 0


def test_T50_history(app):
    c = client(app, "D6")
    html = page(c, POINTS)
    assert html.index(TITLES[26]) < html.index(TITLES[25])
    assert 'data-testid="points-total">7<' in html
    assert 'href="/me/points"' in page(c, STUDENT+"/26?from=points")


def test_T51_absent(app):
    c = client(app, "D6", "S29")
    assert "未签到" in page(c, HISTORY)
    points = page(c, POINTS)
    assert "暂无积分记录" in points and 'data-testid="points-total">0<' in points
    assert "本场未获得积分" in page(c, STUDENT+"/26")
