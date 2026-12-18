"""学生积分。真实流水与尚未入账场次分开构造，余额只取流水。"""
from calendar import monthrange
from datetime import date

from app.accounts.reviews import expire_makeups
from app.checkins.exports import dates
from app.checkins.requests import deadline
from app.common.errors import BusinessError
from app.common.v2 import CATEGORIES
from app.registrations.student import paginate
from app.settings import current
from .repository import mine

TABS = {"all":"全部", "credited":"已到账", "pending":"待到账", "adjustment":"积分调整",
        "uncredited":"未到账"}


def date_range(args, today, term):
    period = args.get("period", "")
    if not period:
        return dates(args)
    if period == "term":
        return term
    if period not in ("1m", "3m"):
        raise BusinessError("REQ04")
    end = date.fromisoformat(today)
    year, month = divmod(end.year * 12 + end.month - 1 - int(period[0]), 12)
    day = min(end.day, monthrange(year,month+1)[1])
    return str(date(year,month+1,day)), today


def unbooked(db, uid, now):
    return db.execute("""
        SELECT a.id activity_id,a.title,a.points,a.category,a.status,a.end_at,a.checkin_end,a.settled_at,
               r.id registration_id,c.checked_at,t.state AS status_label,t.comment
        FROM registrations r JOIN activities a ON a.id=r.activity_id
        LEFT JOIN checkins c ON c.registration_id=r.id
        LEFT JOIN tickets t ON t.id=(
            SELECT max(x.id) FROM tickets x WHERE x.registration_id=r.id AND x.kind='makeup')
        WHERE r.student_id=? AND r.withdrawn_at IS NULL AND a.status IN ('published','settled')
          AND (c.id IS NOT NULL OR a.checkin_end<=?)
          AND NOT EXISTS (SELECT 1 FROM credit_ledger p WHERE p.student_id=r.student_id AND p.activity_id=a.id)
    """, (uid,now))


def history(db, uid, now, args):
    tab = args.get("status","all")
    selected = args.get("activity_id","")
    if selected and (not selected.isascii() or not selected.isdecimal() or len(selected)>19 or int(selected)<1):
        raise BusinessError("REQ04")
    q = args.get("q","").strip()
    category = args.get("category","")
    page = args.get("page","1")
    if (args.keys() - {"activity_id","category","status","period","q","page","from_date","to_date"}
            or tab not in TABS or len(q)>100 or (category and category not in CATEGORIES)
            or len(page)>8 or not page.isascii() or not page.isdecimal() or not int(page)):
        raise BusinessError("REQ04")
    expire_makeups(db)
    settings = current(db)
    term = settings["term_start"], settings["term_end"]
    start, end = date_range(args, now[:10],term)
    ledger = mine(db,uid)
    totals = {}
    semester = 0
    active = {t["registration_id"]:t for t in db.execute("""
        SELECT id,registration_id,kind,state,due_at FROM tickets WHERE applicant_id=?
        AND kind IN ('appeal','makeup') AND state IN ('pending','supplement')
    """, (uid,))}
    entries = []
    for item in ledger:
        aid = item["activity_id"]
        totals[aid] = totals.get(aid,0) + item["amount"]
        stamp = item["credited_at"]
        if term[0] <= stamp[:10] <= term[1]:
            semester += item["amount"]
        adjusted = item["kind"] == "adjustment"
        entries.append(dict(item,stamp=stamp,group="adjustment" if adjusted else "credited",
                            label="已调整" if adjusted else "已到账",
                            reason=item["comment"] if adjusted else "",due=deadline(stamp,7),action="appeal"))

    pending = 0
    for raw in unbooked(db,uid,now):
        item = dict(raw)
        settled = bool(item["settled_at"])
        limit = deadline(item["settled_at"],7) if settled else deadline(item["end_at"])
        stamp = item["settled_at"] or item["checked_at"] or item["checkin_end"]
        waiting = not settled and (item["checked_at"] or item["registration_id"] in active)
        if waiting:
            pending += 1
            label = "待结算" if item["checked_at"] else "补签审核中"
            reason = "已签到，等待管理员结算" if item["checked_at"] else "审核通过后可参与结算"
        else:
            label = "未获得积分"
            reason = {"rejected":"补签未通过", "expired":"补签申请已过期",
                      "withdrawn":"已撤回补签申请"}.get(item["status_label"],"未签到")
            if not settled and now >= limit:
                reason += "，补签已截止"
            if settled and now >= limit:
                reason += "，申诉已截止"
        entries.append(dict(item,stamp=stamp,group="pending" if waiting else "uncredited",
                            label=label, reason=reason, due=limit,
                            action="appeal" if settled else (None if item["checked_at"] else "makeup")))
    hits = []
    upcoming = []
    for row in entries:
        opened = active.get(row["registration_id"])
        if opened:
            row["ticket"] = opened
            if opened["kind"] == "appeal":
                row["label"] = "申诉中"
            if opened["state"] == "supplement":
                row["label"] = "待补充"
        if row["action"] and now < row["due"]:
            upcoming.append(row["due"])
        if ((tab=="all" or row["group"]==tab or (tab=="uncredited" and row.get("settled_at")))
                and (not selected or str(row["activity_id"])==selected)
                and (not category or category==row["category"]) and q.casefold() in row["title"].casefold()
                and start <= row["stamp"][:10] <= end):
            hits.append(row)
    hits.sort(key=lambda r:r["stamp"],reverse=True)
    result = paginate(hits,int(page),20)
    return dict(total=sum(totals.values()), semester=semester, term_start=term[0], term_end=term[1],
                pending=pending, earned_count=sum(score>0 for score in totals.values()), has_history=bool(entries),
                has_ledger=bool(ledger), records=result["activities"], page=result["page"],pages=result["pages"],
                tab=tab, tabs=TABS, server_now=now, boundary=min(upcoming,default=""))
