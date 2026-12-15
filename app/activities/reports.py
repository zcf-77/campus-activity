"""按活动开始日统计。先按授权裁剪参与记录，再筛选、去重和汇总。"""
from io import BytesIO

from flask import g, render_template, request, send_file
from openpyxl import Workbook

from app.accounts.policy import can, scopes
from app.checkins.exports import dates
from app.common import v2
from app.common.access import require
from app.common.errors import BusinessError
from app.common.responses import ok
from app.db import get_db, transaction
from . import bp


def metrics(rows):
    people = {r["student_id"] for r in rows if r["student_id"]}
    count = sum(r["student_id"] is not None for r in rows)
    checked = sum(r["checked"] for r in rows)
    points = sum(r["original"] for r in rows)
    changes = sum(r["changes"] for r in rows)
    return dict(count=count, people=len(people), checked=checked,
                rate=f"{checked/count:.1%}" if count else "—",
                original=points, changes=changes, net=points+changes)


def report(db, filters):
    if filters.keys() - {"from_date", "to_date", "college", "activity_id", "scope"}:
        raise BusinessError("REQ01")
    term = db.execute("SELECT term_start,term_end FROM system_settings WHERE id=1").fetchone()
    if term and all(term) and not {"from_date", "to_date"} & filters.keys():
        start, end = term
    else:
        start, end = dates(filters)
    selected, college = filters.get("activity_id", ""), filters.get("college", "")
    if not isinstance(college, str) or not isinstance(selected, (str, int)):
        raise BusinessError("REQ04")
    if filters.get("scope","") not in ("", "mine"):
        raise BusinessError("REQ04")
    school, allowed = (False, set()) if filters.get("scope") == "mine" else (can("school"), scopes())
    rows = db.execute("""
        WITH totals AS (
            SELECT activity_id,student_id,
                   sum(CASE WHEN kind='original' THEN amount ELSE 0 END) original,
                   sum(CASE WHEN kind='adjustment' THEN amount ELSE 0 END) changes
            FROM credit_ledger GROUP BY activity_id,student_id
        )
        SELECT a.id,a.owner_id,a.title,a.start_at,r.student_id,coalesce(snap.college,u.college,'') college,
               c.id IS NOT NULL checked,coalesce(t.original,0) original,coalesce(t.changes,0) changes
        FROM activities a
        LEFT JOIN registrations r ON r.activity_id=a.id AND r.withdrawn_at IS NULL
        LEFT JOIN registration_snapshots snap ON snap.registration_id=r.id
        LEFT JOIN users u ON u.id=r.student_id
        LEFT JOIN checkins c ON c.registration_id=r.id
        LEFT JOIN totals t ON t.activity_id=a.id AND t.student_id=r.student_id
        WHERE a.status IN ('published','settled')
        ORDER BY a.start_at DESC,a.id DESC,r.id
    """)
    visible = [r for r in rows if school or r["owner_id"] == g.user["id"] or r["college"] in allowed]
    options = {str(r["id"]): r["title"] for r in visible}
    colleges = sorted({r["college"] for r in visible if r["college"]})
    if ((selected != "" and str(selected) not in options)
            or (college and college not in colleges)):
        raise BusinessError("RES01")
    groups, hits = {}, []
    for r in visible:
        if (start <= r["start_at"][:10] <= end and (not selected or str(r["id"]) == str(selected))
                and (not college or r["college"] == college)):
            hits.append(r)
            groups.setdefault(r["id"], []).append(r)
    items = [dict(id=aid, title=group[0]["title"], day=group[0]["start_at"][:10],
                  owned=group[0]["owner_id"] == g.user["id"], **metrics(group))
             for aid, group in groups.items()]
    scope = "全校" if school else "本人负责的活动" + ("及" + "、".join(sorted(allowed)) + "的参与记录" if allowed else "")
    return dict(start=start, end=end if end!="9999-12-31" else "", options=options, colleges=colleges, summary=metrics(hits), items=items, scope=scope)


@bp.get("/admin/statistics")
@require("admin")
def statistics():
    return render_template("activities/statistics.html", **report(get_db(), request.args))


@bp.post("/api/admin/statistics/export-preview")
@bp.post("/api/admin/statistics/export")
@require("admin")
def export_statistics():
    data = v2.payload()
    token = data.pop("preview_token", None)
    with transaction() as db:
        result = report(db, data)
        count = len(result["items"])
        if not count:
            raise BusinessError("EXP01")
        state = ["statistics", data, result["start"], result["end"], result["scope"], result["items"], result["summary"]]
        if request.path.endswith("-preview"):
            return ok(dict(count=count, filename="活动统计", activity_title=result["scope"],
                           preview_token=v2.preview(state)))
        v2.verify(token, state)

        def audit():
            v2.audit(db, "export", "statistics", g.user["id"], {"count":count, "filters":data})
            return {"count":count}
        v2.once(db, "export", state, audit)
    book = Workbook()
    sheet = book.active
    sheet.title = "活动统计"
    sheet.append(["活动", "开始日", "参与人次", "去重人数", "签到人次", "签到率", "原发积分", "调整", "净积分"])
    for item in [*result["items"], dict(title="合计", day="", **result["summary"])]:
        sheet.append([item[k] for k in ("title", "day", "count", "people", "checked", "rate",
                                         "original", "changes", "net")])
        sheet.cell(sheet.max_row, 1).data_type = "s"
    stream = BytesIO()
    book.save(stream)
    stream.seek(0)
    return send_file(stream, as_attachment=True, download_name="活动统计.xlsx")
