import sqlite3

import pytest

from app import migrations
from config import ROOT


def test_v2_to_v3_with_rollback_and_repeat(monkeypatch,tmp_path):
    db=sqlite3.connect(tmp_path/"old.db",isolation_level=None)
    db.executescript((ROOT/"database/schema.sql").read_text(encoding="utf8"))
    db.execute("PRAGMA user_version=2")
    db.executemany("INSERT INTO users(account,name,role,password_hash) VALUES(?,?,?,?)",
                   [(str(i),str(i),"admin" if i<3 else "student","hash") for i in range(1,35)])
    db.executescript((ROOT/"database/seed_demo.sql").read_text(encoding="utf8"))
    before=db.execute("SELECT id,checkin_id,amount,credited_at FROM point_records ORDER BY id").fetchall()
    assert before
    with monkeypatch.context() as patch:
        patch.setattr(migrations,"MODULES",(*migrations.MODULES,"missing.sql"))
        with pytest.raises(FileNotFoundError):
            migrations.upgrade(db)
    assert db.execute("PRAGMA user_version").fetchone()[0]==2
    assert db.execute("SELECT id,checkin_id,amount,credited_at FROM point_records ORDER BY id").fetchall()==before
    assert migrations.upgrade(db)
    assert not migrations.upgrade(db)
    assert db.execute("SELECT id,checkin_id,amount,credited_at FROM credit_ledger ORDER BY id").fetchall()==before
    assert not db.execute("SELECT 1 FROM credit_ledger WHERE student_id IS NULL OR activity_id IS NULL").fetchall()
    assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    assert not db.execute("PRAGMA foreign_key_check").fetchall()
    db.close()
