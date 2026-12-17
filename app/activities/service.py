import hashlib
import json
import re
import secrets
from datetime import datetime, timedelta

from PIL import Image

from app.common import clock, v2
from app.common.errors import BusinessError
from app.common.v2 import CATEGORIES, phase
from app.db import get_db, transaction
from . import repository, scope


TEXT_FIELDS = {"public_contact": 100, "title": 100, "location": 100, "organizer": 100, "description": 2000, "category": 100}
TIME_FIELDS = ("reg_start", "reg_end", "start_at", "end_at", "checkin_start", "checkin_end")
FIELDS = (*TEXT_FIELDS, *TIME_FIELDS, "capacity", "points")
MODE_KEYS = ("lead_minutes", "offset_minutes", "duration_minutes")
META = {"scopes", "wait_enabled", "version", "csrf_token", "request_key", "preview_token", "schedule_mode", "remove_cover", "action"}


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
    if not previous or previous["status"] == "draft":
        form = {"public_contact": "请联系活动主办单位", **form}
    action = form.get("action")
    updating = bool(previous and previous["status"] == "published")
    if updating != (action == "update"):
        raise BusinessError("ACT11")
    if action not in ("save", "publish", "update"):
        raise BusinessError("ACT01", {"action": "请选择保存草稿或发布活动"})
    draft = action == "save"
    data = {}
    for key in FIELDS:
        if updating and key not in form:
            data[key] = previous[key]
            continue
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
    if updating:
        locked = previous["locked"]
        for key in locked:
            if key == "cover_key":
                continue
            old = previous[key]
            offered = data[key] if key in form else old
            if key in TIME_FIELDS and offered and offered[:16] == old[:16]:
                offered = old  # 表单按分钟展示，保留服务器写入的秒值。
            if offered != old:
                raise BusinessError("ACT07")
            data[key] = old
        if mode.get("immediate") and "reg_start" in locked:
            mode.pop("immediate")
        for key, prop in (("reg_end", "lead_minutes"), ("checkin_start", "offset_minutes"),
                          ("checkin_end", "duration_minutes")):
            if key in locked:
                mode.pop(prop, None)
    _schedule(data, mode, now, draft)
    if updating:
        for key in TIME_FIELDS:
            if data[key] and data[key] != previous[key]:
                if key in previous["locked"] or data[key] <= now:
                    raise BusinessError("ACT07")
                if now >= previous["start_at"] and data[key] < previous[key]:
                    raise BusinessError("ACT11")
        if data["capacity"] is not None and data["capacity"] < previous["registered_count"] + previous.get("held", 0):
            raise BusinessError("ACT09")
    for key in FIELDS:
        if not data[key] and (key == "title" or not draft):
            raise BusinessError("ACT01", {key: "请填写此项"})
    if not draft:
        validate_windows(data, now, updating)
    data["status"] = "draft" if draft else "published"
    data["schedule_mode"] = json.dumps(mode, sort_keys=True)
    return data


def editable(db, owner_id, activity_id, now=None):
    a = repository.owned(db, activity_id, owner_id)
    now = now or clock.now()
    if a["status"] == "cancelled":
        raise BusinessError("ACT10")
    if a["status"] == "settled" or (a["status"] == "published" and now >= a["end_at"]):
        raise BusinessError("ACT11")
    locked = set()
    if a["status"] == "published":
        a["public_contact"] = a["public_contact"] or "请联系活动主办单位"
        a["category"] = a["category"] or "其他活动"
        a["organizer"] = a["organizer"] or "未登记"
        if db.execute("SELECT 1 FROM registrations WHERE activity_id=?", (activity_id,)).fetchone():
            locked.update(("title", "category", "organizer", "points"))
        locked.update(key for key in TIME_FIELDS if a[key] <= now)
        if a["start_at"] <= now:
            locked.update((*TEXT_FIELDS, "capacity", "points", "cover_key", "checkin_start"))
    a["held"] = db.execute("""SELECT COUNT(*) FROM waitlist WHERE activity_id=?
                            AND state='held' AND held_until>?""", (activity_id, now)).fetchone()[0]
    a["locked"] = sorted(locked)
    return a


def form_values(owner_id, activity_id):
    a = editable(get_db(), owner_id, activity_id)
    for key in TIME_FIELDS:
        if a[key]:
            a[key] = a[key][:16].replace(" ", "T")
    db = get_db()
    a["scopes"] = json.dumps([dict(zip(scope.KEYS, row)) for row in scope.rules(db, activity_id)])
    row = db.execute("SELECT * FROM revisions WHERE activity_id=? AND editor_id=? AND base_version=?",
                     (activity_id, owner_id, a["version"])).fetchone()
    if row:
        a.update({k: v for k,v in json.loads(row["draft_json"]).items() if k not in a["locked"]})
        a["revision"] = row["version"]
        a["saved_at"] = row["saved_at"]
    a.pop("checkin_code", None)
    return a


def _prepare(db, owner_id, activity_id, form, cover_digest):
    now = clock.now()
    old = editable(db, owner_id, activity_id, now) if activity_id else None
    if old and str(form.get("version")) != str(old["version"]):
        raise BusinessError("REV01")
    if old and "cover_key" in old["locked"] and (cover_digest or form.get("remove_cover") == "1"):
        raise BusinessError("ACT07")
    data = validate(form, now, old)
    previous = scope.rules(db, activity_id) if old else []
    scopes = scope.parse(form["scopes"]) if "scopes" in form else previous
    enabled = form.get("wait_enabled", old["wait_enabled"] if old else "0")
    if str(enabled) not in ("0", "1"):
        raise BusinessError("REQ01")
    data["wait_enabled"] = int(enabled)
    if old and (previous != scopes or data["wait_enabled"] != old["wait_enabled"]):
        if (old["status"] == "published" and now >= old["start_at"] or db.execute(
                """SELECT 1 FROM registrations WHERE activity_id=?
                   UNION ALL SELECT 1 FROM waitlist WHERE activity_id=?""", (activity_id, activity_id)).fetchone()):
            raise BusinessError("ACT07")
    immediate = mode_of(data["schedule_mode"]).get("immediate", False)
    schedule = {key: data[key] for key in TIME_FIELDS}
    if immediate:
        schedule["reg_start"] = "发布时"
    bound = dict(data, scopes=scopes, **schedule, activity_id=activity_id, version=old["version"] if old else None,
                 cover_digest=cover_digest, remove_cover=form.get("remove_cover") == "1")
    members, diff = [], {}
    updating = old and old["status"] == "published"
    if updating:
        members = affected(db, activity_id, now)
        diff = {k: {"before": old[k], "after": data[k]} for k in (*TIME_FIELDS, "location")
                if old[k] != data[k]}
        bound["members"] = members
        bound["locked"] = old["locked"]
    exit_until = data["start_at"] if diff and old["start_at"] > now else None
    enrolled = sum(1 for rid, _ in members if rid > 0)
    info = {"registered": enrolled, "queued": len(members)-enrolled,
            "previous_capacity": old["capacity"] if updating else None,
            "capacity": data["capacity"], "audience": scope.describe(scopes), "schedule": schedule, "affected_count": len(members) if diff else 0,
            "diff": diff, "exit_until": exit_until}
    return data, old, bound, info


def _digest(form, file):
    if form.keys() - {*FIELDS, *META} or form.get("remove_cover", "0") not in ("0", "1"):
        raise BusinessError("REQ01")
    if not file:
        return None
    if form.get("remove_cover") == "1":
        raise BusinessError("REQ01")
    raw = file.read(5000001)
    if len(raw) > 5000000:
        raise BusinessError("FILE01", {"cover": "请上传不超过 5 MB 的图片"})
    digest = hashlib.sha256(raw).hexdigest()
    file.seek(0)
    return digest


def preview(owner_id, activity_id, form, file):
    digest = _digest(form, file)
    if file:
        try:
            with Image.open(file.stream, formats=["JPEG", "PNG"]) as source:
                if source.width * source.height > 20000000:
                    raise BusinessError("FILE02", {"cover":"图片像素过大"})
                source.verify()
        except (Image.DecompressionBombError, OSError, ValueError, SyntaxError) as error:
            raise BusinessError("FILE02", {"cover":"无法识别图片，请重新上传"}) from error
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
                if form["action"] == "update":
                    data["checkin_code"] = old["checkin_code"]
                    data["published_at"] = old["published_at"]
                else:
                    data["checkin_code"] = f"{secrets.randbelow(1000000):06d}"
                    data["published_at"] = clock.now()
            else:
                data["checkin_code"] = data["published_at"] = None
            data["cover_key"] = old["cover_key"] if old and not bound["remove_cover"] else None
            if file:
                data["cover_key"] = v2.save_image(file)
            number = repository.save(db, owner_id, activity_id, data)
            scope.save(db, number, bound["scopes"])
            if old and old["status"] == "published":
                from app.registrations.queue import process
                db.execute("""UPDATE waitlist SET held_until=?,version=version+1
                           WHERE activity_id=? AND state='held' AND held_until>?""",
                           (data["reg_end"],number,data["reg_end"]))
                process(db, number)
            db.execute("DELETE FROM revisions WHERE activity_id=?", (number,))
            version = old["version"] + 1 if old else 1
            if (old and old["status"] == "published" and data["capacity"] == old["registered_count"]
                    and old["capacity"] > data["capacity"] and data["reg_start"] <= clock.now() < data["reg_end"]):
                v2.notify(db, "system", "活动已满员", f"《{data['title']}》报名人数已达上限。",
                          [owner_id], f"full:{number}", number)
            if info["diff"]:
                notify_change(db, number, version, data["title"], info, bound["members"])
            v2.audit(db, form["action"], "activity", number, {"version": version, "diff": info["diff"]})
            return {"activity_id": number, "version": version}
        result = v2.once(db, f"activities.{activity_id or 'new'}", fingerprint, commit)
        return result["activity_id"]


def decorate(activity: dict, now: str) -> dict:
    db = get_db()
    activity["audience"] = scope.describe(scope.rules(db, activity["id"]))
    activity["stage"] = phase(activity, now)
    activity["checking"] = activity["stage"] == "running" and (
        activity["checkin_start"] <= now < activity["checkin_end"]
    )
    published = activity["status"] == "published"
    ended = published and now >= activity["end_at"]
    activity["makeups"] = db.execute("""SELECT count(*) FROM tickets WHERE activity_id=?
        AND kind='makeup' AND state IN ('pending','supplement')""", (activity["id"],)).fetchone()[0] if ended else 0
    activity["can_settle"] = bool(ended and not activity["makeups"] and
        datetime.fromisoformat(now) >= datetime.fromisoformat(activity["end_at"]) + timedelta(hours=24))
    activity["blocked"] = ended and not activity["can_settle"]
    activity["held"] = db.execute("""SELECT COUNT(*) FROM waitlist WHERE activity_id=?
                                      AND state='held' AND held_until>?""", (activity["id"], now)).fetchone()[0]
    activity["can_show_code"] = published and now < activity["checkin_end"]
    capacity = activity["capacity"]
    activity["remaining"] = None if capacity is None else capacity - activity["registered_count"] - activity["held"]
    activity.pop("checkin_code", None)
    return activity


def affected(db, aid, now):
    queued = db.execute("""SELECT -id,student_id FROM waitlist WHERE activity_id=?
                           AND (state='waiting' OR (state='held' AND held_until>?)) ORDER BY id""", (aid, now))
    return repository.active_members(db, aid) + [tuple(row) for row in queued]


def notify_change(db, number, version, title, info, members):
    if not members:
        return
    labels = {"location": "地点", "reg_start": "开始报名", "reg_end": "报名截止",
              "start_at": "活动开始", "end_at": "活动结束",
              "checkin_start": "签到开始", "checkin_end": "签到截止"}
    lines = [f"《{title}》安排有变。"]
    for key, values in info["diff"].items():
        lines.append(f"{labels[key]}由 {values['before']} 调整为 {values['after']}。")
    if info["exit_until"]:
        db.execute("""UPDATE registrations SET change_exit=1
                      WHERE activity_id=? AND withdrawn_at IS NULL""", (number,))
        lines.append(f"已报名者如无法参加，可在 {info['exit_until']} 前退出。")
    v2.notify(db, "system", "活动安排调整", "\n".join(lines), [uid for _, uid in members],
              f"activity-change:{number}:{version}", activity_id=number, scope="全体报名")


def _check_version(data, activity):
    if str(data.get("version")) != str(activity["version"]):
        raise BusinessError("REV01")


def cancel(owner, number, data, confirm):
    keys = {"version", "reason", "preview_token"} if confirm else {"version", "reason"}
    if data.keys() - keys:
        raise BusinessError("REQ01")
    reason = data.get("reason")
    if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 500:
        raise BusinessError("ACT12")
    reason = reason.strip()
    with transaction() as db:
        def execute():
            activity = repository.owned(db, number, owner)
            _check_version(data, activity)
            now = clock.now()
            if activity["status"] == "cancelled":
                raise BusinessError("ACT10")
            if activity["status"] != "published" or activity["start_at"] <= now:
                raise BusinessError("ACT11")
            members = affected(db, number, now)
            bound = {"cancel": number, "reason": reason, "version": activity["version"], "members": members}
            if not confirm:
                return {"preview_token": v2.preview(bound), "affected_count": len(members),
                            "count": len(members), "registered": sum(1 for rid, _ in members if rid > 0)}
            v2.verify(data.get("preview_token"), bound)
            repository.cancel(db, number, owner, reason, now)
            db.execute("""UPDATE waitlist SET state='cancelled',closed_at=?,version=version+1
                          WHERE activity_id=? AND state IN ('waiting','held')""", (now, number))
            db.execute("UPDATE transfers SET state='cancelled',closed_at=? WHERE activity_id=? AND state='pending'",
                       (now, number))
            db.execute("DELETE FROM collaborators WHERE activity_id=?", (number,))
            if members:
                v2.notify(db, "system", "活动已取消", f"《{activity['title']}》已取消。原因：{reason}",
                          [uid for _, uid in members], f"activity-cancel:{number}",
                          activity_id=number, scope="全体报名")
            v2.audit(db, "cancel", "activity", number, {"reason": reason, "count": len(members)})
            return {"activity_id": number, "count": len(members), "version": activity["version"] + 1}
        if not confirm:
            return execute()
        receipt = v2.once(db, "activities.cancel", {"version": data.get("version"), "reason": reason}, execute)
        current = repository.owned(db, number, owner)
        return dict(receipt, cancelled_at=current["cancelled_at"], affected_count=receipt["count"])


def delete_draft(owner, number, data):
    if data.keys() != {"version"}:
        raise BusinessError("REQ01")
    with transaction() as db:
        def execute():
            activity = repository.owned(db, number, owner)
            _check_version(data, activity)
            if activity["status"] != "draft":
                raise BusinessError("ACT11")
            repository.delete_draft(db, number, owner)
            v2.audit(db, "delete", "activity", number, {"title": activity["title"]})
            return {"activity_id": number}
        return dict(v2.once(db, "activities.delete", data, execute), deleted=True)
