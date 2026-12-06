"""T52–T60 请求异常、提交回滚和结果不可判定。"""
from contextlib import contextmanager
import sqlite3

import pytest
from werkzeug.datastructures import MultiDict

from app.checkins import service as checkins
from app.db import get_db
from app.points import service as points
from app.registrations import service as registrations
from tests.conftest import TITLES, add_activity
from tests.support import (ADMIN, CHECK, CODE, FORM, REG, SETTLE, STUDENT, TOKEN, VALID,
                           client, form, page, payload, post, rows, scalar)


def test_T52_bad_request(app):
    c = client(app, "D1")
    payload(post(c, REG, {"student_id": 4}), 400, "REQ01")
    r = c.post(CHECK, data="{", content_type="application/json", headers={"X-CSRF-Token": TOKEN})
    payload(r, 400, "REQ01")
    data = MultiDict([("csrf_token", TOKEN), ("action", "save"), ("title", "甲"), ("title", "乙")])
    assert client(app, user="M1").post(ADMIN, data=data).status_code == 400
    assert scalar(app, "SELECT count(*) FROM activities") == 1
    assert scalar(app, "SELECT count(*) FROM registrations") == 18
    assert scalar(app, "SELECT count(*) FROM checkins") == 0


def test_T53_wrong_method(app):
    payload(client(app, "D1").get(REG), 405, "REQ02")
    assert scalar(app, "SELECT count(*) FROM registrations") == 18


def test_T54_media_type(app):
    r = client(app, "D1").post(REG, data="{}", content_type="text/plain", headers={"X-CSRF-Token": TOKEN})
    payload(r, 415, "REQ03")
    assert scalar(app, "SELECT count(*) FROM registrations") == 18


def unavailable(*args, **kwargs):
    raise sqlite3.OperationalError("测试数据库不可用")


def test_T55_rollback(app, monkeypatch):
    c = client(app, "D5", "M1")
    credit = points.repository.credit
    attempts = []

    def fail_second(db, checkin_id, amount, now):
        attempts.append(checkin_id)
        if len(attempts) == 2:
            unavailable()
        credit(db, checkin_id, amount, now)

    with monkeypatch.context() as patch:
        patch.setattr(points.repository, "credit", fail_second)
        payload(post(c, SETTLE), 503, "SET03")
    assert len(attempts) == 2
    assert scalar(app, "SELECT count(*) FROM point_records") == 0
    assert scalar(app, "SELECT status FROM activities") == "published"
    assert scalar(app, "SELECT settled_at FROM activities") is None
    assert payload(c.get(SETTLE))["total"] == 56
    assert payload(post(c, SETTLE))["replayed"] is False
    assert scalar(app, "SELECT count(*) FROM point_records") == 28


def test_T56_unavailable(app, monkeypatch):
    c = client(app, "D1")
    with monkeypatch.context() as patch:
        patch.setattr(registrations.repository, "insert", unavailable)
        payload(post(c, REG), 503, "SYS01")
    assert scalar(app, "SELECT count(*) FROM registrations") == 18
    assert payload(post(c, REG), 201)["remaining"] == 11


def lose_confirmation(patch, service):
    transaction = service.transaction

    @contextmanager
    def already_committed():
        with transaction() as db:
            yield db
        # 写事务已结束，服务层无法判定提交结果，也不能重读凭证。
        patch.setattr(service, "get_db", unavailable)
        unavailable()

    patch.setattr(service, "transaction", already_committed)


def test_T57_settlement_unknown(app, monkeypatch):
    c = client(app, "D5", "M1")
    with monkeypatch.context() as patch:
        lose_confirmation(patch, points)
        payload(post(c, SETTLE), 503, "SYS02")
    data = payload(c.get(SETTLE))
    assert data["status"] == "settled" and data["total"] == 56
    assert scalar(app, "SELECT count(*) FROM point_records") == 28


def test_T58_unexpected(app, monkeypatch):
    def fail(*args):
        raise RuntimeError("fixture-private-path 021486")

    monkeypatch.setattr(checkins, "code", fail)
    r = client(app, "D3", "M1").get(CODE)
    payload(r, 500, "SYS03")
    assert all(key not in r.text for key in ("fixture-private-path", "021486", "Traceback"))


@pytest.mark.parametrize("edit", [True, False])
def test_T59_lost_redirect(app, monkeypatch, edit):
    c = client(app, "D0", "M1")
    if edit:
        with app.app_context():
            add_activity(get_db(), draft=True)
    wsgi = app.wsgi_app

    def drop_response(environ, start_response):
        response = wsgi(environ, start_response)
        if environ["PATH_INFO"].endswith("/preview"):
            return response
        response.close()
        raise ConnectionResetError("发布后的响应未到达客户端")

    with monkeypatch.context() as patch:
        patch.setattr(app, "wsgi_app", drop_response)
        with pytest.raises(ConnectionResetError):
            form(c, FORM, ADMIN+"/26" if edit else ADMIN)
    assert TITLES[26] in page(c, ADMIN+"/26" if edit else ADMIN)
    row, = rows(app, "SELECT id,status FROM activities")
    assert row["status"] == "published"
    if edit:
        assert row["id"] == 26


@pytest.mark.parametrize("snapshot,service,url,data,table,total", [
    ("D1", registrations, REG, {}, "registrations", 19),
    ("D3", checkins, CHECK, VALID, "checkins", 1),
])
def test_T60_unknown_receipt(app, monkeypatch, snapshot, service, url, data, table, total):
    c = client(app, snapshot)
    with monkeypatch.context() as patch:
        lose_confirmation(patch, service)
        payload(post(c, url, data), 503, "SYS02")
    html = page(c, STUDENT+"/26")
    assert ("已报名" if url == REG else "已签到") in html
    assert scalar(app, f"SELECT count(*) FROM {table}") == total
