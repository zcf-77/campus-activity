import re
import sqlite3

from app.activities.repository import owned
from app.common import clock, v2
from app.common.errors import BusinessError
from app.db import get_db, transaction
from app.registrations.repository import visible
from . import repository


def code(activity_id: int, owner_id: int) -> dict:
    activity = owned(get_db(), activity_id, owner_id)
    if activity["status"] != "published" or clock.now() >= activity["checkin_end"]:
        raise BusinessError("ACT08")
    return {
        "activity_id": activity_id,
        "checkin_code": activity["checkin_code"],
        "checkin_start": activity["checkin_start"],
        "checkin_end": activity["checkin_end"],
    }


def _receipt(activity: dict, replayed: bool) -> dict:
    return {
        "activity_id": activity["id"],
        "checkin_id": activity["checkin_id"],
        "method": activity["method"] or "code",
        "checked_at": activity["checked_at"],
        "replayed": replayed,
    }


def submit(activity_id: int, student_id: int, value: object) -> dict:
    try:
        with transaction() as db:
            activity = visible(db, activity_id, student_id)

            def check():
                if activity["status"] == "cancelled":
                    raise BusinessError("ACT10")
                if activity["checkin_id"]:
                    return _receipt(activity, True)
                if not activity["registration_id"]:
                    raise BusinessError("CHK01")
                now = clock.now()
                if now < activity["checkin_start"]:
                    raise BusinessError("CHK02")
                if now >= activity["checkin_end"] or activity["status"] == "settled":
                    raise BusinessError("CHK03")
                if not isinstance(value, str) or not re.fullmatch("[0-9]{6}", value):
                    raise BusinessError("CHK04", {"checkin_code": "请输入六位数字签到码"})
                if not repository.matches(db, activity_id, value):
                    raise BusinessError("CHK05", {"checkin_code": "签到码错误，请重新输入"})
                activity["checkin_id"] = repository.insert(db, activity["registration_id"], now)
                activity["checked_at"] = now
                v2.notify(db, "system", "签到成功", f"《{activity['title']}》现场签到成功。",
                          [student_id], f"checked:{activity['checkin_id']}", activity_id)
                v2.audit(db, "checkin", "registration", activity["registration_id"])
                return _receipt(activity, False)

            data = v2.once(db, "checkin", {"checkin_code": value}, check)
            return _receipt(activity, data.get("replayed", True))
    except sqlite3.Error:
        try:
            activity = visible(get_db(), activity_id, student_id)
        except sqlite3.Error as error:
            raise BusinessError("SYS02") from error
        if activity["checkin_id"]:
            return _receipt(activity, True)
        raise BusinessError("SYS01")
