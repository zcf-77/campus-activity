from sqlite3 import Connection


def members(db: Connection, activity_id: int, settled: bool) -> list[dict]:
    rows = db.execute("""
        SELECT u.account, u.name, c.checked_at, c.id AS checkin_id,
               CASE WHEN :settled THEN p.amount ELSE a.points END AS amount
          FROM registrations r JOIN users u ON u.id=r.student_id
          JOIN activities a ON a.id=r.activity_id
          JOIN checkins c ON c.registration_id=r.id
          LEFT JOIN point_records p ON p.checkin_id=c.id
         WHERE a.id=:activity_id AND (:settled=0 OR p.id IS NOT NULL)
         ORDER BY r.registered_at,r.id
    """, {"settled": settled, "activity_id": activity_id})
    return [dict(row) for row in rows]


def credit(db: Connection, checkin_id: int, amount: int, now: str) -> None:
    db.execute("""
        INSERT INTO point_records(checkin_id,amount,credited_at) VALUES (?,?,?)
    """, (checkin_id, amount, now))
