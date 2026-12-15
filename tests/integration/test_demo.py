from datetime import datetime, timedelta, timezone

from app import create_app
from app.db import get_db


def test_demo_reopen(tmp_path):
    options = {"DATABASE": str(tmp_path / "demo.db")}
    with create_app("demo", options).app_context():
        db = get_db()
        assert db.execute('''SELECT count(*) FROM units c
            JOIN units m ON m.parent_id=c.id AND m.kind='major'
            JOIN units g ON g.parent_id=m.id AND g.kind='grade'
            JOIN units b ON b.parent_id=g.id AND b.kind='class'
            WHERE c.kind='college' ''').fetchone()[0] == 312
        assert db.execute('''SELECT count(*) FROM users WHERE role='student' AND student_no
            IS NOT NULL AND college IS NOT NULL AND major IS NOT NULL AND entry_year IS NOT NULL
            AND class_name IS NOT NULL AND mobile IS NOT NULL AND email IS NOT NULL''').fetchone()[0] == 234
        assert db.execute("SELECT count(*) FROM users WHERE department IS NOT NULL AND job IS NOT NULL").fetchone()[0] == 20
        assert db.execute('SELECT count(*) FROM registrations').fetchone()[0] > 500
        assert db.execute('SELECT count(*) FROM credit_ledger').fetchone()[0] > 300
        assert not db.execute('''SELECT s.id FROM settlements s JOIN credit_ledger l
            ON s.activity_id=l.activity_id GROUP BY s.id HAVING s.total<>sum(l.amount)''').fetchall()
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
