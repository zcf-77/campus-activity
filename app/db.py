"""每个应用上下文维护一个连接，写事务先取得 SQLite 写锁。"""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from flask import current_app, g
from werkzeug.security import generate_password_hash

from config import ROOT
from .migrations import upgrade


def get_db():
    if "db" not in g:
        db = sqlite3.connect(current_app.config["DATABASE"], isolation_level=None, timeout=8)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        g.db = db
    return g.db


def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@contextmanager
def transaction():
    db = get_db()
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
        db.commit()
    except Exception:
        try:
            db.rollback()
        finally:
            close_db()
        raise


def seed_demo(db):
    users = [("admin01", "管理员", "admin"), ("admin02", "活动部", "admin")]
    names = ["林同学", "陈同学", "钟同学", "潘同学"]
    users.extend((f"student{i:02}", names[i-1] if i <= 4 else f"同学{i:02}", "student")
                 for i in range(1, 33))
    db.executemany("INSERT INTO users(account,name,role,password_hash) VALUES(?,?,?,?)",
                   [(a, n, r, generate_password_hash(p)) for (a, n, r), p in
                    zip(users, ["Admin519!"] * 2 + ["Student519!"] * 32)])
    # 逐条在当前事务执行，避免 executescript 提前提交。
    sql = (ROOT / "database/seed_demo.sql").read_text(encoding="utf-8")
    statement = ""
    for line in sql.splitlines(True):
        statement += line
        if sqlite3.complete_statement(statement):
            db.execute(statement)
            statement = ""
    if statement.strip():
        raise ValueError("演示数据脚本不完整")


def init_app(app):
    app.teardown_appcontext(close_db)
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    with app.app_context():
        db = get_db()
        upgrading = db.execute("PRAGMA user_version").fetchone()[0] < 2
        initial = upgrade(db)
        if app.config["MODE"] == "demo":
            with transaction():
                if not db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                    seed_demo(db)
                    initial = True
                    upgrading = True
                if initial and not db.execute("SELECT 1 FROM grants WHERE capability='system'").fetchone():
                    from .common.clock import now
                    db.executemany("""INSERT INTO grants(user_id,capability,valid_from)
                        SELECT id,?,? FROM users WHERE account='admin01' AND role='admin'""",
                                   [(p, now()) for p in ("school", "system")])
                if upgrading:
                    from .common.clock import now
                    db.executemany("""INSERT OR IGNORE INTO admin_grants SELECT id,?,? FROM users
                                      WHERE account='admin01' AND role='admin'""",
                                   [(p, now()) for p in ("student_manage", "campus_publish")])
