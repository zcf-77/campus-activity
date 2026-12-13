import math
import time
from datetime import datetime, timedelta

import click

from app.common.clock import now
from app.common.v2 import notify
from app.db import transaction
from . import bp


def scan():
    """只补当前仍有效的提醒，返回至下一轮的等待秒数。"""
    from app.registrations.queue import scan as process_queue
    process_queue()
    from app.notices.plans import scan as dispatch
    dispatch()
    from app.points.service import pending
    wait = 60
    with transaction() as db:
        stamp = now()
        instant = datetime.fromisoformat(stamp)
        rows = db.execute("""
            SELECT id,owner_id,title,checkin_start,checkin_end,end_at
            FROM activities WHERE status='published'
        """)
        for row in rows:
            for value in (row["checkin_start"], row["end_at"]):
                if value > stamp:
                    wait = min(wait, math.ceil((datetime.fromisoformat(value) - instant).total_seconds()))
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
