from sqlite3 import Connection


def matches(db: Connection, activity_id: int, code: str) -> bool:
    return db.execute("""
        SELECT 1 FROM activities WHERE id=? AND checkin_code=? AND status='published'
    """, (activity_id, code)).fetchone() is not None


def insert(db: Connection, registration_id: int, now: str) -> int:
    return db.execute("""
        INSERT INTO checkins(registration_id,checked_at) VALUES (?,?)
    """, (registration_id, now)).lastrowid
