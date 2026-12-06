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
    columns = ("title", "location", "organizer", "category", "description", "capacity", "points",
               "reg_start", "reg_end", "start_at", "end_at", "checkin_start", "checkin_end",
               "schedule_mode", "status", "checkin_code", "published_at", "cover_key")
    if activity_id is None:
        fields = ", ".join(columns)
        placeholders = ", ".join(f":{key}" for key in columns)
        return db.execute(
            f"INSERT INTO activities (owner_id, {fields}) VALUES (:owner_id, {placeholders})", params
        ).lastrowid
    assignments = ", ".join(f"{key}=:{key}" for key in columns)
    cursor = db.execute(
        f"UPDATE activities SET {assignments}, version=version+1 WHERE id=:id AND owner_id=:owner_id",
        params,
    )
    if cursor.rowcount != 1:
        raise BusinessError("REV01")
    return activity_id


def mark_settled(db: Connection, activity_id: int, owner_id: int, now: str) -> None:
    cursor = db.execute("""
        UPDATE activities SET status='settled', settled_at=?
         WHERE id=? AND owner_id=? AND status='published' AND end_at<=?
    """, (now, activity_id, owner_id, now))
    if cursor.rowcount != 1:
        raise BusinessError("SET03")
