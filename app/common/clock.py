from datetime import datetime, timedelta, timezone

from flask import current_app


def now() -> str:
    clock = current_app.config.get("CLOCK")
    if clock:
        return clock()
    return datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
