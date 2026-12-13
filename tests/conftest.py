"""第八阶段固定快照。写测试只允许使用单次 pytest 分配的临时库。"""
from pathlib import Path

import pytest
from werkzeug.security import generate_password_hash

from app import create_app
from app.db import get_db


PASSWORD = "Test519!"
_PASSWORD_HASH = generate_password_hash(PASSWORD)
CLOCKS = {
    "D0": "24 08:00:00", "D1": "26 10:00:00", "D2": "26 11:59:50",
    "D3": "26 14:08:00", "D4": "26 14:30:00", "D5": "27 16:00:00",
    "D6": "27 16:10:00", "D7": "27 16:00:00", "L": "26 10:00:00",
}
TITLES = {25: "社区服务", 26: "志愿服务培训", 27: "讲座交流会",
          28: "校友分享会", 29: "阅读沙龙"}


@pytest.fixture
def app(tmp_path):
    path = tmp_path / "test.db"
    application = create_app("test", {
        "DATABASE": str(path), "DEMO_INBOX": True, "CLOCK": lambda: "2026-12-26 10:00:00",
    })
    application.config["FIXTURE_DB"] = path.resolve()
    return application


def set_clock(app, stamp):
    app.config["CLOCK"] = lambda: "2026-12-" + stamp


def add_activity(db, number=26, draft=False):
    owner = 2 if number == 28 else 1
    if draft:
        db.execute("INSERT INTO activities (id, owner_id, title) VALUES (?,?,?)",
                   (number, owner, TITLES[number]))
        return
    day = 25 if number == 25 else 26
    start = f"2026-12-{day-2} 09:00:00"
    date = f"2026-12-{day} "
    db.execute("""
        INSERT INTO activities
          (id, owner_id, title, location, description, capacity, points,
           reg_start, reg_end, start_at, end_at, checkin_start, checkin_end,
           checkin_code, status)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,'published')
    """, (number, owner, TITLES[number], "综合楼 201", "志愿服务流程培训",
          30, 5 if number == 25 else 2, start, date+"12:00:00",
          date+"14:00:00", date+"16:00:00", date+"14:00:00", date+"14:30:00",
          {25: "021484", 26: "021486", 27: "021485", 28: "021487"}[number]))


def _participation(db, number, students, arrivals=0, settled=False):
    day = 25 if number == 25 else 26
    credited = f"2026-12-{day+1 if day==26 else day} 16:05:00"
    for index, student in enumerate(students):
        registration = db.execute("""
            INSERT INTO registrations(activity_id,student_id,registered_at)
            VALUES (?,?,?)
        """, (number, student+2, f"2026-12-{day-1} 10:00:{index:02}")).lastrowid
        if index < arrivals:
            checkin = db.execute("""
                INSERT INTO checkins(registration_id,checked_at) VALUES (?,?)
            """, (registration, f"2026-12-{day} 14:08:{index:02}")).lastrowid
            if settled:
                db.execute("""
                    INSERT INTO point_records(checkin_id,amount,credited_at) VALUES (?,?,?)
                """, (checkin, 5 if number == 25 else 2, credited))
    if settled:
        db.execute("UPDATE activities SET status='settled', settled_at=? WHERE id=?",
                   (credited, number))


def load_snapshot(app, snapshot):
    set_clock(app, CLOCKS[snapshot])
    target = app.config["FIXTURE_DB"]
    if (app.config["MODE"] != "test" or not app.testing or app.config["PORT"] != 5001
            or app.config["HOST"] != "127.0.0.1" or target.name != "test.db"
            or Path(app.config["DATABASE"]).resolve() != target):
        raise ValueError("快照只能加载到本次测试临时库")
    with app.app_context():
        db = get_db()
        if Path(db.execute("PRAGMA database_list").fetchone()[2]).resolve() != target:
            raise ValueError("实际连接与临时测试库不一致")
        with db:
            db.execute("BEGIN")
            for table in ("system_settings","jobs", "dispatch_plans", "waitlist", "transfers", "collaborators", "revisions", "activity_scopes", "ticket_events", "tickets", "identifiers", "preferences", "sessions",
                          "login_events", "grants", "challenges", "recipients", "notifications", "request_receipts", "audit_logs",
                          "admin_grants", "point_records", "settlements", "checkins", "registrations", "activities", "users"):
                db.execute(f"DELETE FROM {table}")
            users = [(1, "admin01", "测试管理员01", "admin"),
                     (2, "admin02", "测试管理员02", "admin")]
            users.extend((n+2, f"stu{n:02}", f"测试学生{n:02}", "student") for n in range(1, 33))
            db.executemany("""
                INSERT INTO users (id,account,name,role,password_hash) VALUES (?,?,?,?,?)
            """, [(*user, _PASSWORD_HASH) for user in users])
            if snapshot == "D0":
                return
            if snapshot == "D7":
                add_activity(db, 27)
                _participation(db, 27, [1])
                return
            add_activity(db)
            if snapshot in ("D1", "L"):
                _participation(db, 26, range(2, 20))
            elif snapshot == "D2":
                _participation(db, 26, range(1, 30))
            else:
                _participation(db, 26, range(1, 31), 0 if snapshot == "D3" else 28,
                               snapshot == "D6")
            if snapshot in ("D6", "L"):
                add_activity(db, 25)
                _participation(db, 25, [1], 1, True)
            if snapshot == "L":
                add_activity(db, 27)
                _participation(db, 27, range(1, 31))
                add_activity(db, 28)
                add_activity(db, 29, draft=True)
