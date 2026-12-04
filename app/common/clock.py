from datetime import datetime, timedelta, timezone

from flask import current_app


def now() -> str:
    clock = current_app.config.get("CLOCK")
    if clock:
        return clock()
    return datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")


def next_boundary(rows, stamp):
    """取本页下一次会影响操作资格的时刻，包括当前被筛选隐藏的活动。"""
    fields = ("reg_start", "reg_end", "start_at", "end_at", "checkin_start", "checkin_end")
    return min((row[f] for row in rows if row.get("status") == "published"
                for f in fields if row.get(f) and row[f] > stamp), default="")
