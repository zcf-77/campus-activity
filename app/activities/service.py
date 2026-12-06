import re
import secrets
from datetime import datetime

from app.common import clock
from app.common.errors import BusinessError
from app.common.v2 import phase
from app.db import get_db, transaction
from . import repository


TEXT_FIELDS = {"title": 100, "location": 100, "description": 2000}
TIME_FIELDS = ("reg_start", "reg_end", "start_at", "end_at", "checkin_start", "checkin_end")
FIELDS = (*TEXT_FIELDS, *TIME_FIELDS, "capacity", "points")


def validate(form: dict, now: str) -> dict:
    action = form.get("action")
    if action not in ("save", "publish"):
        raise BusinessError("ACT01", {"action": "请选择保存草稿或发布活动"})
    publish = action == "publish"
    data = {}
    for key in FIELDS:
        value = form.get(key, "").strip()
        if not value:
            if key == "title" or publish:
                raise BusinessError("ACT01", {key: "请填写此项"})
            data[key] = None
        elif key in TEXT_FIELDS:
            if len(value) > TEXT_FIELDS[key]:
                raise BusinessError("ACT02", {key: f"不能超过 {TEXT_FIELDS[key]} 字"})
            data[key] = value
        elif key in TIME_FIELDS:
            try:
                if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}", value):
                    raise ValueError
                data[key] = datetime.fromisoformat(value).isoformat(" ", timespec="seconds")
            except ValueError:
                raise BusinessError("ACT04", {key: "请填写有效的日期和时间"}) from None
        else:
            digits = value.lstrip("0")
            if not re.fullmatch(r"[0-9]{1,19}", digits) or int(digits) > 2**63 - 1:
                raise BusinessError("ACT03", {key: "请填写正整数"})
            data[key] = int(digits)
    if publish:
        validate_windows(data, now)
    data["status"] = "published" if publish else "draft"
    data["checkin_code"] = f"{secrets.randbelow(1000000):06d}" if publish else None
    return data


def validate_windows(data: dict, now: str) -> None:
    for start, end in (("reg_start", "reg_end"), ("start_at", "end_at"),
                       ("checkin_start", "checkin_end")):
        if data[start] >= data[end]:
            raise BusinessError("ACT04", {end: "截止时间须晚于开始时间"})
    if not now < data["reg_end"] <= data["start_at"]:
        raise BusinessError("ACT05", {"reg_end": "报名截止须晚于当前时间且不晚于活动开始"})
    if data["checkin_start"] < data["start_at"]:
        raise BusinessError("ACT06", {"checkin_start": "签到开始时间不能早于活动开始时间"})
    if data["checkin_end"] > data["end_at"]:
        raise BusinessError("ACT06", {"checkin_end": "签到截止时间不能晚于活动结束时间"})


def editable(db, owner_id: int, activity_id: int) -> dict:
    activity = repository.owned(db, activity_id, owner_id)
    if activity["status"] != "draft":
        raise BusinessError("ACT07")
    return activity


def form_values(owner_id: int, activity_id: int) -> dict:
    activity = editable(get_db(), owner_id, activity_id)
    for key in TIME_FIELDS:
        if activity[key]:
            activity[key] = activity[key][:16].replace(" ", "T")
    return activity


def save(owner_id: int, activity_id: int | None, form: dict) -> int:
    with transaction() as db:
        if activity_id is not None:
            editable(db, owner_id, activity_id)
        data = validate(form, clock.now())
        return repository.save(db, owner_id, activity_id, data)


def decorate(activity: dict, now: str) -> dict:
    activity["stage"] = phase(activity, now)
    activity["checking"] = activity["stage"] == "running" and (
        activity["checkin_start"] <= now < activity["checkin_end"]
    )
    published = activity["status"] == "published"
    activity["can_settle"] = published and now >= activity["end_at"]
    activity["can_show_code"] = published and now < activity["checkin_end"]
    capacity = activity["capacity"]
    activity["remaining"] = None if capacity is None else capacity - activity["registered_count"]
    activity.pop("checkin_code", None)
    return activity
