import sqlite3

import pytest

from app import migrations
from config import ROOT


def test_legacy_migration_and_rollback(monkeypatch):
    db = sqlite3.connect(":memory:", isolation_level=None)
    db.executescript((ROOT / "tests/data/v1.sql").read_text(encoding="utf8"))
    db.execute("INSERT INTO users VALUES (1,'001','hash','历史学生','student')")
    with monkeypatch.context() as m:
        m.setattr(migrations, "_copy", lambda db: db.execute("SELECT * FROM missing"))
        with pytest.raises(sqlite3.OperationalError):
            migrations.upgrade(db)
    assert db.execute("SELECT * FROM users").fetchone()[1] == "001"
    assert migrations.upgrade(db)
    assert not migrations.upgrade(db)
    assert db.execute("SELECT account,enabled,student_no FROM users").fetchone() == ("001", 1, None)
    db.execute("PRAGMA user_version=99")
    with pytest.raises(ValueError):
        migrations.upgrade(db)
