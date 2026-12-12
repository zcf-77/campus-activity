"""现场协作者只获单场任务，不取得导出和结算权。"""
from app.activities.repository import owned
from app.activities.team import allowed
from app.common.errors import BusinessError


def venue(db, aid, uid, task="roster"):
    record = db.execute("SELECT owner_id FROM activities WHERE id=?", (aid,)).fetchone()
    if not record:
        raise BusinessError("RES01")
    owner = record[0]
    if owner != uid and not (allowed(db, aid, uid, task)
                             or task == "roster" and allowed(db, aid, uid, "checkin")):
        raise BusinessError("RES01")
    data = owned(db, aid, owner)
    data["may_check"] = owner == uid or allowed(db, aid, uid, "checkin")
    return data
