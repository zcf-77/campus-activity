from sqlite3 import Connection


def mine(db: Connection, student_id: int) -> list[dict]:
    rows = db.execute("""
        SELECT p.id, p.activity_id, a.title, a.category, p.amount, p.credited_at, p.kind,
               p.ticket_id, r.id AS registration_id, t.comment
          FROM credit_ledger p JOIN activities a ON a.id=p.activity_id
          JOIN registrations r ON r.activity_id=a.id AND r.student_id=p.student_id AND r.withdrawn_at IS NULL
          LEFT JOIN tickets t ON t.id=p.ticket_id
         WHERE p.student_id=?
         ORDER BY p.credited_at DESC, p.id DESC
    """, (student_id,))
    return [dict(row) for row in rows]


def members(db: Connection, activity_id: int, settled: bool) -> list[dict]:
    rows = db.execute("""
        SELECT r.id registration_id, u.id student_id, u.student_no, u.account, u.name, c.method, c.checked_at, c.id AS checkin_id,
               CASE WHEN :settled THEN p.amount ELSE a.points END AS amount
          FROM registrations r JOIN users u ON u.id=r.student_id
          JOIN activities a ON a.id=r.activity_id
          JOIN checkins c ON c.registration_id=r.id
          LEFT JOIN point_records p ON p.checkin_id=c.id AND p.kind='original'
         WHERE r.withdrawn_at IS NULL AND a.id=:activity_id AND (:settled=0 OR p.id IS NOT NULL)
         ORDER BY r.registered_at,r.id
    """, {"settled": settled, "activity_id": activity_id})
    return [dict(row) for row in rows]


def credit(db: Connection, checkin_id: int, amount: int, now: str) -> None:
    db.execute("""
        INSERT INTO point_records(checkin_id,amount,credited_at,activity_id,student_id,settlement_id,operator_id)
        SELECT c.id,?,?,r.activity_id,r.student_id,s.id,s.operator_id
        FROM checkins c JOIN registrations r ON c.registration_id=r.id
        JOIN settlements s ON s.activity_id=r.activity_id WHERE c.id=?
    """, (amount, now, checkin_id))
    if not db.execute("SELECT changes()").fetchone()[0]:
        raise ValueError("缺少积分结算关联记录")
