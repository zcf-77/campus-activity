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


def _receipt(activity: dict, replayed: bool) -> dict:
    return {
        "activity_id": activity["id"],
        "registration_id": activity["registration_id"],
        "registered_at": activity["registered_at"],
        "remaining": activity["capacity"] - activity["registered_count"],
        "replayed": replayed,
    }


def register(activity_id: int, student_id: int) -> dict:
    try:
        with transaction() as db:
            activity = repository.visible(db, activity_id, student_id)
            if activity["registration_id"]:
                return _receipt(activity, True)
            now = clock.now()
            if now < activity["reg_start"]:
                raise BusinessError("REG01")
            if now >= activity["reg_end"] or activity["status"] == "settled":
                raise BusinessError("REG02")
            if activity["registered_count"] >= activity["capacity"]:
                raise BusinessError("REG03")
            activity["registration_id"] = repository.insert(db, activity_id, student_id, now)
            activity["registered_at"] = now
            activity["registered_count"] += 1
            return _receipt(activity, False)
    except sqlite3.Error:
        # 提交结果可能未知，按本人和活动重查后再决定是否可以重试。
        try:
            activity = repository.visible(get_db(), activity_id, student_id)
        except sqlite3.Error as error:
            raise BusinessError("SYS02") from error
        if activity["registration_id"]:
            return _receipt(activity, True)
        if activity["registered_count"] >= activity["capacity"]:
            raise BusinessError("REG03")
        raise BusinessError("SYS01")
