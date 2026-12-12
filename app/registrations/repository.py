from sqlite3 import Connection

from app.activities import scope
from app.common.errors import BusinessError


_STUDENT = """
    SELECT a.wait_enabled,
           (SELECT COUNT(*) FROM waitlist WHERE activity_id=a.id AND state='held') AS held,
           a.owner_id, a.version, r.change_exit, c.method, a.id, a.title, a.location, a.description, a.capacity, a.points,
           a.reg_start, a.reg_end, a.start_at, a.end_at, a.checkin_start, a.checkin_end,
           a.status, a.settled_at, r.id AS registration_id, r.registered_at,
           c.id AS checkin_id, c.checked_at, p.amount, p.credited_at,
           (SELECT COUNT(*) FROM registrations WHERE activity_id=a.id AND withdrawn_at IS NULL) AS registered_count
      FROM activities a
      LEFT JOIN registrations r ON r.activity_id=a.id AND r.student_id=? AND r.withdrawn_at IS NULL
      LEFT JOIN checkins c ON c.registration_id=r.id
      LEFT JOIN (SELECT activity_id,student_id,SUM(amount) amount,MAX(credited_at) credited_at
                 FROM credit_ledger GROUP BY activity_id,student_id) p
           ON p.activity_id=a.id AND p.student_id=r.student_id
     WHERE a.status IN ('published','settled','cancelled')
"""


def visible(db: Connection, activity_id: int, student_id: int) -> dict:
    row = db.execute(_STUDENT + " AND a.id=?", (student_id, activity_id)).fetchone()
    if not row:
        raise BusinessError("RES01")
    return dict(row)


def insert(db: Connection, activity_id: int, student_id: int, now: str) -> int:
    return db.execute("""
        INSERT INTO registrations(activity_id,student_id,registered_at,scope_snapshot) VALUES (?,?,?,?)
    """, (activity_id, student_id, now, scope.describe(scope.rules(db, activity_id)))).lastrowid
