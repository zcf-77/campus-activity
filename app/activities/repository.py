from sqlite3 import Connection

from app.common.errors import BusinessError


_SUMMARY = """
    SELECT a.*,
           (SELECT COUNT(*) FROM registrations r
            WHERE r.activity_id=a.id AND r.withdrawn_at IS NULL) AS registered_count,
           (SELECT COUNT(*) FROM registrations r JOIN checkins c ON c.registration_id=r.id
            WHERE r.activity_id=a.id AND r.withdrawn_at IS NULL) AS checked_count
    FROM activities a
"""


def owned(db: Connection, activity_id: int, owner_id: int) -> dict:
    row = db.execute(_SUMMARY + " WHERE a.id=? AND a.owner_id=?", (activity_id, owner_id)).fetchone()
    if not row:
        raise BusinessError("RES01")
    return dict(row)


def by_owner(db: Connection, owner_id: int, status: str) -> list[dict]:
    rows = db.execute(
        _SUMMARY + """ WHERE a.owner_id=? AND (?='all' OR a.status=?)
                       ORDER BY a.id DESC""",
        (owner_id, status, status),
    )
    return [dict(row) for row in rows]


def save(db: Connection, owner_id: int, activity_id: int | None, values: dict) -> int:
    params = {**values, "owner_id": owner_id, "id": activity_id}
    if activity_id is None:
        cursor = db.execute("""
            INSERT INTO activities (
                owner_id,title,location,description,capacity,points,reg_start,reg_end,
                start_at,end_at,checkin_start,checkin_end,status,checkin_code
            ) VALUES (
                :owner_id,:title,:location,:description,:capacity,:points,:reg_start,:reg_end,
                :start_at,:end_at,:checkin_start,:checkin_end,:status,:checkin_code
            )
        """, params)
        return cursor.lastrowid
    cursor = db.execute("""
        UPDATE activities
           SET title=:title, location=:location, description=:description,
               capacity=:capacity, points=:points, reg_start=:reg_start, reg_end=:reg_end,
               start_at=:start_at, end_at=:end_at, checkin_start=:checkin_start,
               checkin_end=:checkin_end, status=:status, checkin_code=:checkin_code
         WHERE id=:id AND owner_id=:owner_id AND status='draft'
    """, params)
    if cursor.rowcount != 1:
        raise BusinessError("ACT07")
    return activity_id


def mark_settled(db: Connection, activity_id: int, owner_id: int, now: str) -> None:
    cursor = db.execute("""
        UPDATE activities SET status='settled', settled_at=?
         WHERE id=? AND owner_id=? AND status='published' AND end_at<=?
    """, (now, activity_id, owner_id, now))
    if cursor.rowcount != 1:
        raise BusinessError("SET03")
