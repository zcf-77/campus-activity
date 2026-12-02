import sqlite3

from app.common import clock
from app.common.errors import BusinessError
from app.db import get_db, transaction
from . import repository


def decorate(activity: dict, now: str) -> dict:
    activity["remaining"] = activity["capacity"] - activity["registered_count"]
    if activity["status"] == "settled":
        phase = "已结算"
    elif now < activity["reg_start"]:
        phase = "待报名"
    elif now < activity["reg_end"]:
        phase = "报名中" if activity["remaining"] else "已满"
    elif now < activity["start_at"]:
        phase = "待开始"
    elif now < activity["end_at"]:
        phase = "进行中"
    else:
        phase = "待结算"
    activity["phase"] = phase
    activity["can_register"] = phase == "报名中" and not activity["registration_id"]
    activity["can_checkin"] = bool(
        activity["registration_id"] and not activity["checkin_id"]
        and activity["checkin_start"] <= now < activity["checkin_end"]
    )
    return activity
