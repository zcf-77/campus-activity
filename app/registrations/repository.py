from sqlite3 import Connection

from app.common.errors import BusinessError


def roster(db: Connection, activity_id: int, page: int) -> list[dict]:
    rows = db.execute("""
        SELECT u.account, u.name, r.registered_at, c.checked_at, p.amount, p.credited_at
          FROM registrations r JOIN users u ON u.id = r.student_id
          LEFT JOIN checkins c ON c.registration_id=r.id
          LEFT JOIN point_records p ON p.checkin_id=c.id
         WHERE r.activity_id=?
         ORDER BY r.registered_at, r.id LIMIT 20 OFFSET ?
    """, (activity_id, (page - 1) * 20))
    return [dict(row) for row in rows]


_STUDENT = """
    SELECT a.owner_id, a.version, r.change_exit, c.method, a.id, a.title, a.location, a.description, a.capacity, a.points,
           a.reg_start, a.reg_end, a.start_at, a.end_at, a.checkin_start, a.checkin_end,
           a.status, a.settled_at, r.id AS registration_id, r.registered_at,
           c.id AS checkin_id, c.checked_at, p.amount, p.credited_at,
           (SELECT COUNT(*) FROM registrations WHERE activity_id=a.id AND withdrawn_at IS NULL) AS registered_count
      FROM activities a
      LEFT JOIN registrations r ON r.activity_id=a.id AND r.student_id=? AND r.withdrawn_at IS NULL
      LEFT JOIN checkins c ON c.registration_id=r.id
      LEFT JOIN point_records p ON p.checkin_id=c.id
     WHERE a.status IN ('published','settled','cancelled')
"""


def visible(db: Connection, activity_id: int, student_id: int) -> dict:
    row = db.execute(_STUDENT + " AND a.id=?", (student_id, activity_id)).fetchone()
    if not row:
        raise BusinessError("RES01")
    return dict(row)


def catalog(db: Connection, student_id: int, now: str) -> list[dict]:
    rows = db.execute(_STUDENT + """
        ORDER BY (a.end_at<=?),
                 CASE WHEN a.end_at>? THEN a.start_at END ASC,
                 a.start_at DESC, a.id ASC
    """, (student_id, now, now))
    return [dict(row) for row in rows]


def mine(db: Connection, student_id: int) -> list[dict]:
    rows = db.execute(_STUDENT + " AND r.id IS NOT NULL ORDER BY a.start_at DESC, a.id",
                      (student_id,))
    return [dict(row) for row in rows]


def insert(db: Connection, activity_id: int, student_id: int, now: str) -> int:
    return db.execute("""
        INSERT INTO registrations(activity_id,student_id,registered_at) VALUES (?,?,?)
    """, (activity_id, student_id, now)).lastrowid
