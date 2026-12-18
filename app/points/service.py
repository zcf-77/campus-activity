import sqlite3

from app.accounts.reviews import expire_makeups
from app.activities.repository import mark_settled, owned
from app.checkins.requests import deadline
from app.common import clock, v2
from app.common.errors import BusinessError
from app.db import get_db, transaction
from . import repository


def mine(student_id: int) -> tuple[list[dict], int]:
    records = repository.mine(get_db(), student_id)
    return records, sum(row["amount"] for row in records)


def pending(db, aid):
    return db.execute("""SELECT COUNT(*) FROM tickets WHERE activity_id=?
                         AND kind='makeup' AND state IN ('pending','supplement')""", (aid,)).fetchone()[0]


def _eligible(db, activity_id: int, owner_id: int, now: str) -> dict:
    activity = owned(db, activity_id, owner_id)
    if activity["status"] == "cancelled":
        raise BusinessError("ACT10")
    if activity["status"] == "draft":
        raise BusinessError("SET01")
    if activity["status"] == "published":
        expire_makeups(db, activity_id)
    if activity["status"] != "settled" and now < activity["end_at"]:
        raise BusinessError("SET02")
    if activity["status"] != "settled" and (now < deadline(activity["end_at"]) or pending(db, activity_id)):
        raise BusinessError("SET04")
    return activity


def _result(db, activity: dict, replayed: bool) -> dict:
    members = repository.members(db, activity["id"], activity["status"] == "settled")
    for member in members:
        member.pop("student_id")
    manual = sum(m["method"] == "manual" for m in members)
    changes = []
    if activity["status"] == "settled":
        changes = [dict(r) for r in db.execute("""
            SELECT p.ticket_id,p.amount,p.credited_at,u.name,coalesce(u.student_no,u.account) AS student_no
            FROM credit_ledger p JOIN users u ON p.student_id=u.id
            WHERE p.activity_id=? AND p.kind='adjustment' ORDER BY p.credited_at DESC,p.id DESC
        """, (activity["id"],))]
    original = sum(member["amount"] for member in members)
    adjustment_total = sum(c["amount"] for c in changes)
    operator = db.execute("SELECT name FROM users WHERE id=?", (activity["settled_by"],)).fetchone()
    return {
        "activity_id": activity["id"],
        "status": activity["status"],
        "version": activity["version"],
        "eligible_at": deadline(activity["end_at"]),
        "pending": 0,
        "count": len(members),
        "manual": manual, "onsite": len(members) - manual,
        "registered": activity["registered_count"],
        "absent": activity["registered_count"] - len(members),
        "settled_by": operator[0] if operator else None,
        "points": activity["points"],
        "total": original,
        "adjustments": changes,
        "adjustment_total": adjustment_total,
        "net_total": original + adjustment_total,
        "settled_at": activity["settled_at"],
        "members": members,
        "replayed": replayed,
    }


def preview(activity_id: int, owner_id: int) -> dict:
    db = get_db()
    activity = _eligible(db, activity_id, owner_id, clock.now())
    data = _result(db, activity, False)
    if activity["status"] == "published":
        data["preview_token"] = v2.preview(data)
    return data


def settle(activity_id: int, owner_id: int, body: dict) -> dict:
    try:
        with transaction() as db:
            now = clock.now()
            activity = _eligible(db, activity_id, owner_id, now)
            def credit():
                if activity["status"] == "settled":
                    return {"activity_id": activity_id, "replayed": True}
                current = _result(db, activity, False)
                v2.verify(body.get("preview_token"), current)
                db.execute("""INSERT INTO settlements(activity_id,operator_id,settled_at,source_version,
                                  roster_digest,count,points,total) VALUES(?,?,?,?,?,?,?,?)""",
                           (activity_id, owner_id, now, activity["version"], v2.digest(current["members"]),
                            current["count"], current["points"], current["total"]))
                for member in repository.members(db, activity_id, False):
                    repository.credit(db, member["checkin_id"], member["amount"], now)
                    v2.notify(db, "system", "积分到账",
                              f"《{activity['title']}》已到账 {member['amount']} 分。",
                              [member["student_id"]], f"credit:{member['checkin_id']}", activity_id)
                mark_settled(db, activity_id, owner_id, now)
                v2.audit(db, "settle", "activity", activity_id,
                         dict(count=current["count"], total=current["total"]))
                return {"activity_id": activity_id, "replayed": False}

            outcome = v2.once(db, "settle", body, credit)
            return _result(db, owned(db, activity_id, owner_id), outcome.get("replayed", True))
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
