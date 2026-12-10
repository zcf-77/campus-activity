"""第八阶段测试共用入口与只读核账。"""
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.db import get_db
from tests.conftest import TITLES, load_snapshot

ADMIN = "/admin/activities"
STUDENT = "/activities"
REG = "/api/activities/26/registrations"
CHECK = "/api/activities/26/checkins"
CODE = "/api/admin/activities/26/code"
SETTLE = "/api/admin/activities/26/settlement"
VALID = {"checkin_code": "021486"}
FORM = {
    "title": TITLES[26], "location": "综合楼 201", "description": "志愿服务流程培训",
    "capacity": "30", "points": "2", "action": "publish",
    "reg_start": "2026-12-24T09:00", "reg_end": "2026-12-26T12:00",
    "start_at": "2026-12-26T14:00", "end_at": "2026-12-26T16:00",
    "checkin_start": "2026-12-26T14:00", "checkin_end": "2026-12-26T14:30",
}
TOKEN = "fixture-token"


def client(app, snapshot=None, user="S01"):
    if snapshot:
        load_snapshot(app, snapshot)
    c = app.test_client()
    with c.session_transaction() as session:
        session["user_id"] = int(user[1:]) + (2 if user.startswith("S") else 0)
        session["session_version"] = 1
        session["csrf_token"] = TOKEN
        from app.auth.devices import key
        session["device"] = uuid4().hex
        with app.app_context():
            session["device_id"] = get_db().execute(
                "INSERT INTO sessions(user_id,token_hash,expires_at,session_version) VALUES(?,?,'2030-01-01',1)",
                (session["user_id"],key(session["device"]))).lastrowid
    return c


def form(c, data, path=ADMIN):
    if path.startswith(ADMIN):
        data = {"category": "志愿服务", "organizer": "校团委", **data}
        target = {}
        if path != ADMIN:
            aid = path.split("/")[-1]
            target["activity_id"] = aid
            data.setdefault("version", str(scalar(c.application,
                "SELECT COALESCE(MAX(version),1) FROM activities WHERE id=?", (aid,))))
        if data.get("action") == "publish":
            response = post(c, "/api/admin/activities/preview", {**data, **target})
            if response.status_code == 200:
                data["preview_token"] = response.json["data"]["preview_token"]
        data["request_key"] = uuid4().hex
    return c.post(path, data={"csrf_token": TOKEN, **data})


def post(c, path, data=None):
    if path.endswith("/settlement") and data is None:
        result = c.get(path)
        if result.status_code == 200 and "preview_token" in result.json["data"]:
            data = {"preview_token": result.json["data"]["preview_token"]}
    if path == REG and not data:
        preflight = post(c, REG.replace("/registrations", "/registration-preview"), {})
        if preflight.status_code == 200:
            data = {"preview_token": preflight.json["data"]["preview_token"]}
    return c.post(path, json=data if data is not None else {},
                  headers={"X-CSRF-Token": TOKEN, "Idempotency-Key": uuid4().hex})


def page(c, path):
    r = c.get(path)
    assert r.status_code == 200, (path, r.status_code)
    return r.get_data(as_text=True)


def payload(r, status=200, code="OK"):
    assert r.status_code == status, (r.status_code, r.get_data(as_text=True)[:500])
    assert r.is_json
    obj = r.get_json()
    assert obj["code"] == code and isinstance(obj["message"], str)
    assert isinstance(obj["errors"], dict)
    if code == "OK":
        assert obj["errors"] == {}
        assert isinstance(obj["data"], dict)
    else:
        assert obj["data"] is None and obj["message"]
    return obj["data"]


def rows(app, sql, params=()):
    with app.app_context():
        return get_db().execute(sql, params).fetchall()


def scalar(app, sql, params=()):
    return rows(app, sql, params)[0][0]


def race(app, users, path, data=None):
    gate = Barrier(len(users))

    def send(user):
        c = client(app, user=user)
        gate.wait(timeout=10)
        return post(c, path, data)

    with ThreadPoolExecutor(max_workers=len(users)) as pool:
        return sorted(pool.map(send, users), key=lambda r: r.status_code)
