from app.db import get_db
from app.migrations import upgrade
from tests.conftest import add_activity


def test_registration_preserves_original_college(app):
    with app.app_context():
        db = get_db()
        db.executemany("INSERT INTO users(account,name,role,password_hash) VALUES(?,?,?,?)",
                       [("teacher","教师","admin","!"),("s","同学","student","!")])
        add_activity(db)
        db.execute("INSERT INTO registrations(activity_id,student_id,registered_at) VALUES(26,2,'2026-12-25 11:00:00')")
        db.execute("UPDATE users SET college='甲院' WHERE id=2")
        db.execute("UPDATE users SET college='乙院' WHERE id=2")
        assert db.execute("SELECT college FROM registration_snapshots").fetchone()[0] == "甲院"
        db.commit()
        assert not upgrade(db)
