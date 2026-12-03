from datetime import datetime, timedelta, timezone

from app import create_app
from app.db import get_db


def test_demo_reopen(tmp_path):
    options = {"DATABASE": str(tmp_path / "demo.db")}
    with create_app("demo", options).app_context():
        db = get_db()
        active = db.execute("SELECT * FROM activities WHERE title='志愿服务现场签到'").fetchone()
        now = datetime.now(timezone(timedelta(hours=8)))
        tomorrow = (now + timedelta(days=1)).replace(hour=8)
        assert active["checkin_start"] <= now.strftime("%Y-%m-%d %H:%M:%S")
        assert tomorrow.strftime("%Y-%m-%d %H:%M:%S") < active["checkin_end"]
        db.execute("INSERT INTO activities(owner_id,title) VALUES(1,'重启保留样本')")
        count = db.execute("SELECT count(*) FROM activities").fetchone()[0]
    with create_app("demo", options).app_context():
        db = get_db()
        assert db.execute("SELECT count(*) FROM activities").fetchone()[0] == count
        assert db.execute("SELECT count(*) FROM activities WHERE title='重启保留样本'").fetchone()[0] == 1
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
