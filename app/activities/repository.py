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
    columns = ("public_contact", "wait_enabled", "title", "location", "organizer", "category", "description", "capacity", "points",
               "reg_start", "reg_end", "start_at", "end_at", "checkin_start", "checkin_end",
               "schedule_mode", "status", "checkin_code", "published_at", "cover_key")
    if activity_id is None:
        fields = ", ".join(columns)
        placeholders = ", ".join(f":{key}" for key in columns)
        return db.execute(
            f"INSERT INTO activities (owner_id, creator_id, {fields}) VALUES (:owner_id,:owner_id, {placeholders})", params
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
        UPDATE activities SET status='settled', settled_by=owner_id, version=version+1, settled_at=?
         WHERE id=? AND owner_id=? AND status='published' AND end_at<=?
    """, (now, activity_id, owner_id, now))
    if cursor.rowcount != 1:
        raise BusinessError("SET03")


def active_members(db, activity_id):
    return [tuple(row) for row in db.execute("""
        SELECT id, student_id FROM registrations
        WHERE activity_id=? AND withdrawn_at IS NULL ORDER BY id
    """, (activity_id,))]


def members(db, activity_id, state, query):
    rows = db.execute("""
        SELECT r.id AS registration_id, r.registered_at, r.withdrawn_at,
               u.name, u.account, u.student_no, u.class_name, c.method, c.checked_at, p.original, p.adjustment, p.amount
        FROM registrations r JOIN users u ON u.id=r.student_id
        LEFT JOIN checkins c ON c.registration_id=r.id
        LEFT JOIN (
            SELECT student_id, SUM(CASE WHEN kind='original' THEN amount ELSE 0 END) original,
                   SUM(CASE WHEN kind='adjustment' THEN amount ELSE 0 END) adjustment, SUM(amount) amount
            FROM credit_ledger WHERE activity_id=? GROUP BY student_id
        ) p ON p.student_id=r.student_id AND r.withdrawn_at IS NULL
        WHERE r.activity_id=? AND (r.withdrawn_at IS NOT NULL)=?
        ORDER BY r.registered_at, r.id
    """, (activity_id, activity_id, state == "withdrawn"))
    return [dict(r) for r in rows if (state != "present" or r["checked_at"])
            and (state != "absent" or not r["checked_at"])
            and (query in r["name"].casefold() or query in (r["student_no"] or r["account"]).casefold())]


def credit_summary(db, activity_id):
    return db.execute("""
        SELECT COALESCE(SUM(CASE WHEN kind='original' THEN amount ELSE 0 END),0) original,
               COALESCE(SUM(CASE WHEN kind='adjustment' THEN amount ELSE 0 END),0) adjustment,
               COALESCE(SUM(amount),0) net
        FROM credit_ledger WHERE activity_id=?
    """, (activity_id,)).fetchone()


def notices(db, activity_id):
    return db.execute("""
        SELECT n.id,n.sender_id,n.title,n.pinned,n.parent_id,n.withdrawn_at,
               CASE WHEN n.withdrawn_at IS NULL THEN n.body END body,
               n.scope,n.sent_at,COUNT(*) AS sent,
               COUNT(r.read_at) AS seen FROM notifications n
        JOIN recipients r ON r.notice_id=n.id WHERE n.activity_id=?
          AND (n.kind='activity' OR n.event_key LIKE 'activity-change:%'
               OR n.event_key LIKE 'activity-cancel:%')
        GROUP BY n.id ORDER BY n.sent_at DESC, n.id DESC
    """, (activity_id,)).fetchall()


def history(db, activity_id):
    return db.execute("""
        SELECT log.action, log.created_at, log.summary, u.name
        FROM audit_logs log LEFT JOIN users u ON u.id=log.actor_id
        WHERE log.target_type='activity' AND log.target_id=?
        ORDER BY log.created_at DESC, log.id DESC
    """, (str(activity_id),)).fetchall()


def cancel(db, number, owner, reason, now):
    result = db.execute("""
        UPDATE activities SET status='cancelled', cancel_reason=?, cancelled_at=?,
               checkin_code=NULL, version=version+1
        WHERE id=? AND owner_id=? AND status='published' AND start_at>?
    """, (reason, now, number, owner, now))
    if result.rowcount != 1:
        raise BusinessError("ACT11")


def delete_draft(db, number, owner):
    result = db.execute("DELETE FROM activities WHERE id=? AND owner_id=? AND status='draft'",
                        (number, owner))
    if result.rowcount != 1:
        raise BusinessError("ACT11")
