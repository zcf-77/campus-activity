from app.db import get_db


def personal_data(uid):
    return dict(get_db().execute("""
        SELECT unit_type,intro,entry_year,gender,job,account,name,student_no,college,major,class_name,department,mobile,email,
               hide_time_help,version,avatar_key FROM users WHERE id=?
    """, (uid,)).fetchone())


def overview(user):
    db = get_db()
    uid = user["id"]
    if user["role"] == "student":
        counts = db.execute("""
            SELECT count(*),count(c.id),(SELECT COALESCE(SUM(amount),0) FROM credit_ledger WHERE student_id=?)
            FROM registrations r JOIN activities a ON r.activity_id=a.id
            LEFT JOIN checkins c ON c.registration_id=r.id
            WHERE r.student_id=? AND r.withdrawn_at IS NULL AND a.status!='cancelled'
        """, (uid,uid)).fetchone()
        return [("参加活动", counts[0], "/me/registrations"), ("完成签到", counts[1], ""),
                ("累计积分", counts[2], "/me/points")], []
    total = db.execute("SELECT count(*) FROM activities WHERE owner_id=?", (uid,)).fetchone()[0]
    enrolled = db.execute("""
        SELECT count(*) FROM activities a JOIN registrations r ON a.id=r.activity_id
        WHERE a.owner_id=? AND r.withdrawn_at IS NULL AND a.status IN ('published','settled')
    """, (uid,)).fetchone()[0]
    logs = db.execute("""
        SELECT l.action,l.created_at,a.title,a.id FROM audit_logs l
        LEFT JOIN activities a ON l.target_type IN ('activity','activities')
          AND CAST(a.id AS TEXT)=l.target_id AND a.owner_id=l.actor_id
        WHERE l.actor_id=? ORDER BY l.created_at DESC,l.id DESC LIMIT 4
    """, (uid,)).fetchall()
    return [("所管活动", total, "/admin/activities"), ("报名总人次", enrolled, "/admin/attendance")], logs
