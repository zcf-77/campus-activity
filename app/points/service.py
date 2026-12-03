import sqlite3

from app.activities.repository import mark_settled, owned
from app.common import clock
from app.common.errors import BusinessError
from app.db import get_db, transaction
from . import repository


def mine(student_id: int) -> tuple[list[dict], int]:
    records = repository.mine(get_db(), student_id)
    return records, sum(row["amount"] for row in records)


def _eligible(db, activity_id: int, owner_id: int, now: str) -> dict:
    activity = owned(db, activity_id, owner_id)
    if activity["status"] == "draft":
        raise BusinessError("SET01")
    if activity["status"] != "settled" and now < activity["end_at"]:
        raise BusinessError("SET02")
    return activity


def _result(db, activity: dict, replayed: bool) -> dict:
    members = repository.members(db, activity["id"], activity["status"] == "settled")
    for member in members:
        member.pop("checkin_id")
    return {
        "activity_id": activity["id"],
        "status": activity["status"],
        "count": len(members),
        "points": activity["points"],
        "total": sum(member["amount"] for member in members),
        "settled_at": activity["settled_at"],
        "members": members,
        "replayed": replayed,
    }


def preview(activity_id: int, owner_id: int) -> dict:
    db = get_db()
    activity = _eligible(db, activity_id, owner_id, clock.now())
    return _result(db, activity, False)


def settle(activity_id: int, owner_id: int) -> dict:
    try:
        with transaction() as db:
            now = clock.now()
            activity = _eligible(db, activity_id, owner_id, now)
            if activity["status"] == "settled":
                return _result(db, activity, True)
            for member in repository.members(db, activity_id, False):
                repository.credit(db, member["checkin_id"], member["amount"], now)
            mark_settled(db, activity_id, owner_id, now)
            activity.update(status="settled", settled_at=now)
            return _result(db, activity, False)
    except sqlite3.Error:
        # 提交可能已经生效。仅在重查确认未结算时允许重新发放。
        try:
            db = get_db()
            activity = owned(db, activity_id, owner_id)
            if activity["status"] == "settled":
                return _result(db, activity, True)
        except sqlite3.Error as error:
            raise BusinessError("SYS02") from error
        raise BusinessError("SET03")
