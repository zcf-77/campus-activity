import hashlib
import json
import re
import secrets
from datetime import datetime, timedelta

from app.common import clock, v2
from app.common.errors import BusinessError
from app.common.v2 import CATEGORIES, phase
from app.db import get_db, transaction
from . import repository


TEXT_FIELDS = {"title": 100, "location": 100, "organizer": 100, "description": 2000, "category": 100}
TIME_FIELDS = ("reg_start", "reg_end", "start_at", "end_at", "checkin_start", "checkin_end")
FIELDS = (*TEXT_FIELDS, *TIME_FIELDS, "capacity", "points")
MODE_KEYS = ("lead_minutes", "offset_minutes", "duration_minutes")
META = {"version", "csrf_token", "request_key", "preview_token", "schedule_mode", "remove_cover", "action"}


def mode_of(raw):
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (ValueError, RecursionError):
            raise BusinessError("ACT04", {"schedule_mode": "请重新设置自动时间"}) from None
    if (not isinstance(raw, dict) or raw.keys() - {"immediate", *MODE_KEYS}
            or type(raw.get("immediate", False)) is not bool):
        raise BusinessError("ACT04", {"schedule_mode": "请重新设置自动时间"})
    for key in MODE_KEYS:
        n = raw.get(key)
        if n is not None and (type(n) is not int or n < int(key == "duration_minutes") or n > 525600):
            raise BusinessError("ACT04", {"schedule_mode": "请检查自动时间的分钟数"})
    return {k: v for k, v in raw.items() if v is not None}


def _instant(raw, key):
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}", raw):
            raise ValueError
        return datetime.fromisoformat(raw).isoformat(" ")
    except ValueError:
        raise BusinessError("ACT04", {key: "请填写有效的日期和时间"}) from None


def _shift(stamp, minutes):
    try:
        return (datetime.fromisoformat(stamp) + timedelta(minutes=minutes)).isoformat(" ")
    except OverflowError:
        raise BusinessError("ACT04", {"start_at": "安排超出支持的时间范围"}) from None


def _schedule(data, mode, now, draft):
    if mode.get("immediate"):
        data["reg_start"] = None if draft else now
    if data["start_at"] and "lead_minutes" in mode:
        lead = mode["lead_minutes"]
        end = _shift(data["start_at"], -lead)
        if lead == 120 and data["reg_start"] and end <= data["reg_start"]:
            end = data["start_at"]
        data["reg_end"] = end
    if data["start_at"] and "offset_minutes" in mode:
        data["checkin_start"] = _shift(data["start_at"], mode["offset_minutes"])
    if data["checkin_start"] and "duration_minutes" in mode:
        end = _shift(data["checkin_start"], mode["duration_minutes"])
        data["checkin_end"] = min(data["end_at"] or end, end)


def validate_windows(data, now, updating=False):
    for start, end in (("reg_start", "reg_end"), ("start_at", "end_at"),
                       ("checkin_start", "checkin_end")):
        if data[start] >= data[end]:
            raise BusinessError("ACT04", {end: "截止时间须晚于开始时间"})
    if not updating and data["reg_start"] < now:
        raise BusinessError("ACT05", {"reg_start": "请选择未来时间，或勾选发布后立即报名"})
    if data["reg_end"] > data["start_at"]:
        raise BusinessError("ACT05", {"reg_end": "报名截止时间不能晚于活动开始"})
    if data["checkin_start"] < data["start_at"]:
        raise BusinessError("ACT06", {"checkin_start": "签到开始时间不能早于活动开始时间"})
    if data["checkin_end"] > data["end_at"]:
        raise BusinessError("ACT06", {"checkin_end": "签到截止时间不能晚于活动结束时间"})


def validate(form, now, previous=None):
    action = form.get("action")
    if action not in ("save", "publish"):
        raise BusinessError("ACT01", {"action": "请选择保存草稿或发布活动"})
    draft = action == "save"
    data = {}
    for key in FIELDS:
        raw = form.get(key, "")
        if type(raw) is int and key in ("capacity", "points"):
            raw = str(raw)
        if not isinstance(raw, str):
            raise BusinessError("REQ01")
        value = raw.strip()
        if not value:
            data[key] = None
        elif key in TEXT_FIELDS:
            if len(value) > TEXT_FIELDS[key]:
                raise BusinessError("ACT02", {key: f"不能超过 {TEXT_FIELDS[key]} 字"})
            data[key] = value
        elif key in TIME_FIELDS:
            data[key] = _instant(value, key)
        else:
            digits = value.lstrip("0")
            if not re.fullmatch(r"[0-9]{1,19}", digits) or int(digits) > 2**63 - 1:
                raise BusinessError("ACT03", {key: "请填写正整数"})
            data[key] = int(digits)
    if data["category"] and data["category"] not in CATEGORIES:
        raise BusinessError("ACT13", {"category": "请选择活动分类"})
    mode = mode_of(form.get("schedule_mode", {}))
    _schedule(data, mode, now, draft)
    for key in FIELDS:
        if not data[key] and (key == "title" or not draft):
            raise BusinessError("ACT01", {key: "请填写此项"})
    if not draft:
        validate_windows(data, now)
    data["status"] = "draft" if draft else "published"
    data["schedule_mode"] = json.dumps(mode, sort_keys=True)
    return data


def editable(db, owner_id, activity_id):
    a = repository.owned(db, activity_id, owner_id)
    if a["status"] != "draft":
        raise BusinessError("ACT07")
    return a


def form_values(owner_id, activity_id):
    a = editable(get_db(), owner_id, activity_id)
    for key in TIME_FIELDS:
        if a[key]:
            a[key] = a[key][:16].replace(" ", "T")
    a.pop("checkin_code", None)
    return a


def _prepare(db, owner_id, activity_id, form, cover_digest):
    old = editable(db, owner_id, activity_id) if activity_id else None
    if old and str(form.get("version")) != str(old["version"]):
        raise BusinessError("REV01")
    now = clock.now()
    data = validate(form, now, old)
    immediate = mode_of(data["schedule_mode"]).get("immediate", False)
    schedule = {key: data[key] for key in TIME_FIELDS}
    if immediate:
        schedule["reg_start"] = "发布时"
    bound = dict(data, **schedule, activity_id=activity_id, version=old["version"] if old else None,
                 cover_digest=cover_digest, remove_cover=form.get("remove_cover") == "1")
    return data, old, bound, {"schedule": schedule, "affected_count": 0, "diff": {}}


def _digest(form, file):
    if form.keys() - {*FIELDS, *META} or form.get("remove_cover", "0") not in ("0", "1"):
        raise BusinessError("REQ01")
    if not file:
        return None
    if form.get("remove_cover") == "1":
        raise BusinessError("REQ01")
    digest = hashlib.sha256(file.read()).hexdigest()
    file.seek(0)
    return digest


def preview(owner_id, activity_id, form, file):
    digest = _digest(form, file)
    with transaction() as db:
        _, _, bound, info = _prepare(db, owner_id, activity_id, form, digest)
    return dict(info, preview_token=v2.preview(bound))


def save(owner_id, activity_id, form, file=None):
    digest = _digest(form, file)
    fingerprint = {k: v for k, v in form.items() if k not in ("csrf_token", "preview_token", "request_key")}
    fingerprint["cover_digest"] = digest

    with transaction() as db:
        def commit():
            data, old, bound, info = _prepare(db, owner_id, activity_id, form, digest)
            if data["status"] != "draft":
                v2.verify(form.get("preview_token"), bound)
                data["checkin_code"] = f"{secrets.randbelow(1000000):06d}"
                data["published_at"] = clock.now()
            else:
                data["checkin_code"] = data["published_at"] = None
            data["cover_key"] = old["cover_key"] if old and not bound["remove_cover"] else None
            if file:
                data["cover_key"] = v2.save_image(file)
            number = repository.save(db, owner_id, activity_id, data)
            version = old["version"] + 1 if old else 1
            v2.audit(db, form["action"], "activity", number, {"version": version})
            return {"activity_id": number, "version": version}
        result = v2.once(db, f"activities.{activity_id or 'new'}", fingerprint, commit)
        return result["activity_id"]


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
