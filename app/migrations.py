"""将首版五张表在同一个事务中复制到新结构。"""
import sqlite3

from config import ROOT


BASE = ("users", "activities", "registrations", "checkins", "point_records")
VERSION = 3
MODULES = ("settings.sql", "dispatch.sql", "activities.sql", "accounts.sql", "grade.sql", "ledger.sql",
           "registration_snapshots.sql", "affiliation.sql")


def _schema(db, name="schema.sql"):
    sql = (ROOT / "database" / name).read_text(encoding="utf8")
    statement = ""
    for line in sql.splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            db.execute(statement)
            statement = ""
    if statement.strip():
        raise ValueError("数据库结构脚本不完整")


def _copy(db):
    for table in BASE:
        columns = ",".join(r[1] for r in db.execute(f"PRAGMA table_info(old_{table})"))
        db.execute(f"INSERT INTO {table} ({columns}) SELECT {columns} FROM old_{table}")
        if db.execute(f"SELECT {columns} FROM old_{table} EXCEPT SELECT {columns} FROM {table}").fetchone():
            raise ValueError(f"{table} 升级数据不一致")
    for table in reversed(BASE):
        db.execute(f"DROP TABLE old_{table}")


def upgrade(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        changed = version != VERSION
        if version not in (2, VERSION):
            tables = {r[0] for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            if version not in (0, 1) or tables and tables != set(BASE):
                raise ValueError("不支持的数据库版本或结构")
            if tables:
                for index in ("idx_owner_status", "idx_roster", "idx_student"):
                    db.execute(f"DROP INDEX IF EXISTS {index}")
                for table in BASE:
                    db.execute(f"ALTER TABLE {table} RENAME TO old_{table}")
            _schema(db)
            if tables:
                _copy(db)
        if version < VERSION:
            before = db.execute("SELECT count(*),sum(amount) FROM point_records").fetchone()
            _schema(db, "v3.sql")
            after = db.execute("SELECT count(*),sum(amount) FROM point_records").fetchone()
            if tuple(before) != tuple(after):
                raise ValueError("积分迁移不一致")
        for module in MODULES:
            if not db.execute("SELECT 1 FROM installed_modules WHERE name=?", (module,)).fetchone():
                _schema(db, module)
                db.execute("INSERT INTO installed_modules VALUES(?)", (module,))
                changed = True
        if db.execute("PRAGMA foreign_key_check").fetchone() or db.execute(
                "PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("升级后的引用或完整性检查未通过")
        db.execute(f"PRAGMA user_version = {VERSION}")
        db.commit()
        return changed
    except Exception:
        db.rollback()
        raise
