import math
import time
from datetime import datetime, timedelta

import click

from app.common.clock import now
from app.common.v2 import notify
from app.db import transaction
from . import bp


def scan():
    try:
        result = _scan()
        with transaction() as db:
            db.execute("""UPDATE jobs SET state='done',last_error=NULL,lease_until=NULL
                          WHERE event_key='reminder-scan' AND state<>'done'""")
        return result
    except Exception as exc:
        try:
            with transaction() as db:
                db.execute("""INSERT INTO jobs(event_key,target_type,target_id,run_at,state,attempts,last_error)
                  VALUES('reminder-scan','scheduler','scan',?,'failed',1,?)
                  ON CONFLICT(event_key) DO UPDATE SET run_at=excluded.run_at,state='failed',
                   attempts=attempts+1,last_error=excluded.last_error,lease_until=NULL""",
                           (now(),type(exc).__name__))
        except Exception:
            from flask import current_app
            current_app.logger.exception("未能登记任务异常")
        raise


def student_alerts(db, row, instant):
    aid = row["id"]
    stamp = now()
    for channel, field, minutes, title in (
            ("deadline","reg_end",60,"报名即将截止"),("start","start_at",30,"活动即将开始"),
            ("checkin","checkin_start",0,"请及时签到")):
        at = row[field]
        if minutes:
            if not 0 < (datetime.fromisoformat(at)-instant).total_seconds() <= minutes*60:
                continue
        elif not at <= stamp < row["checkin_end"]:
            continue
        if channel == "deadline":
            ids = db.execute("""SELECT student_id FROM waitlist WHERE activity_id=?
                              AND state IN ('held','waiting')""",(aid,))
        else:
            ids = db.execute("""SELECT r.student_id FROM registrations r JOIN users u ON u.id=r.student_id
                LEFT JOIN checkins c ON r.id=c.registration_id WHERE r.activity_id=? AND r.withdrawn_at IS NULL
                AND u.enabled=1 AND c.id IS NULL""",(aid,))
        for uid, in ids.fetchall():
            notify(db,"system",title,f"《{row['title']}》 · {at[:16]}",[uid],
                   f"student-{channel}:{aid}:{uid}:{at}",aid)


def _scan():
    """只补当前仍有效的提醒，返回至下一轮的等待秒数。"""
    from app.registrations.queue import scan as process_queue
    process_queue()
    from app.notices.plans import scan as dispatch
    dispatch()
    from app.points.service import pending
    wait = 60
    with transaction() as db:
        from app.accounts.reviews import deadlines
        deadlines(db)
        stamp = now()
        instant = datetime.fromisoformat(stamp)
        rows = db.execute("""
            SELECT id,owner_id,title,reg_end,start_at,checkin_start,checkin_end,end_at
            FROM activities WHERE status='published'
        """)
        for row in rows:
            for value in (row["checkin_start"], row["end_at"]):
                if value > stamp:
                    wait = min(wait, math.ceil((datetime.fromisoformat(value) - instant).total_seconds()))
            student_alerts(db,row,instant)
            aid = row["id"]
            if row["checkin_start"] <= stamp < row["checkin_end"]:
                event, title = "checkin-open", "签到已开放"
                body = f"《{row['title']}》已可签到，截止 {row['checkin_end']}。"
            elif instant >= datetime.fromisoformat(row["end_at"])+timedelta(days=1) and not pending(db,aid):
                event, title = "pending", "活动待结算"
                body = f"《{row['title']}》已结束，请核对签到名单并结算积分。"
            else:
                continue
            notify(db, "system", title, body, [row["owner_id"]], f"{event}:{aid}",
                   activity_id=aid, scope="创建者")
    return max(1, wait)


@bp.cli.command("reminders")
@click.option("--once", is_flag=True, help="仅复核一次。")
def reminders(once):
    """向活动创建者投递签到与待结算提醒。"""
    while True:
        seconds = scan()
        if once:
            click.echo(f"已复核，下一次检查间隔 {seconds} 秒。")
            break
        time.sleep(seconds)
