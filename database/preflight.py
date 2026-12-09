"""升级前只读核查，不创建或改写原始数据库。"""
import sqlite3
from pathlib import Path


def inspect(path):
    db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version not in range(4) or db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("数据库结构或完整性异常")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("存在孤立引用")
        return version, {t: db.execute("SELECT count(*) FROM " + t).fetchone()[0]
                         for t in ("users", "activities", "registrations", "checkins", "point_records")}
    finally:
        db.close()


if __name__ == "__main__":
    print(inspect(Path(__file__).resolve().parents[1] / "instance/demo.db"))
