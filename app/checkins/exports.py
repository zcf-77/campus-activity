from datetime import date
from io import BytesIO

from flask import g, request, send_file
from openpyxl import Workbook

from app.activities.repository import members, owned
from app.common import v2
from app.common.access import require
from app.common.errors import BusinessError
from app.common.responses import ok
from app.db import transaction
from . import bp


def dates(args):
    start, end = args.get("from_date", ""), args.get("to_date", "")
    try:
        for value in (start, end):
            if value != "" and date.fromisoformat(value).isoformat() != value:
                raise ValueError
        if start and end and start > end:
            raise ValueError
    except (TypeError, ValueError) as exc:
        raise BusinessError("REQ04") from exc
    return start, end or "9999-12-31"


def rows(db, aid, data):
    uid = g.user["id"]
    if aid is not None:
        a = owned(db, aid, uid)
        if a["status"] == "draft":
            raise BusinessError("ACT11")
        if data.get("type") == "roster":
            state, query = data.get("state", "active"), data.get("q", "")
            if (data.keys() - {"type", "state", "q"} or not isinstance(query, str)
                    or state not in ("active", "present", "absent", "withdrawn")):
                raise BusinessError("REQ04")
            fields = ["活动", "学号", "姓名", "班级", "报名时间", "退出时间", "签到方式", "签到时间"]
            records = members(db, aid, state, query.strip().casefold())
            return fields, [[a["title"], r["student_no"] or r["account"], r["name"], r["class_name"],
                             r["registered_at"], r["withdrawn_at"],
                             {"manual": "补签", "code": "现场签到"}.get(r["method"], "未签到"),
                             r["checked_at"]] for r in records]
        if data != {"type": "points"} or a["status"] != "settled":
            raise BusinessError("ACT11")
    else:
        if data.keys() - {"activity_id", "from_date", "to_date"}:
            raise BusinessError("REQ01")
        target = data.get("activity_id")
        if target not in (None, ""):
            if not str(target).isascii() or not str(target).isdecimal() or len(str(target)) > 18:
                raise BusinessError("REQ04")
            aid = int(target)
            owned(db, aid, uid)
    start, end = dates(data)
    result = db.execute("""SELECT a.title,COALESCE(u.student_no,u.account),u.name,u.class_name,
                                  p.amount,p.credited_at,
                                  CASE p.kind WHEN 'adjustment' THEN '申诉调整' ELSE '结算发放' END,
                                  p.ticket_id, a.settled_at, a.id
        FROM credit_ledger p JOIN users u ON p.student_id=u.id
        JOIN activities a ON a.id=p.activity_id WHERE a.owner_id=? AND a.status='settled'
        AND (? IS NULL OR a.id=?) AND substr(a.settled_at,1,10) BETWEEN ? AND ?
        ORDER BY a.settled_at DESC,a.id DESC,p.credited_at DESC,p.id DESC""", (uid, aid, aid, start, end))
    return ["活动", "学号", "姓名", "班级", "积分", "到账时间", "类型", "申请编号", "结算时间", "活动编号"], [list(r) for r in result]


@bp.post("/api/admin/activities/<int:id>/export-preview")
@bp.post("/api/admin/activities/<int:id>/export")
@bp.post("/api/admin/settlements/export-preview")
@bp.post("/api/admin/settlements/export")
@require("admin")
def export(id=None):
    if request.args:
        raise BusinessError("REQ01")
    data = v2.payload()
    token = data.pop("preview_token", None)
    with transaction() as db:
        fields, records = rows(db, id, data)
        if not records:
            raise BusinessError("EXP01")
        state = ["export", id, data, records]
        if request.path.endswith("-preview"):
            target = id or data.get("activity_id") or None
            title = records[0][0] if target else "全部活动"
            preview = dict(count=len(records), activity_id=target, activity_title=title,
                           preview_token=v2.preview(state))
            if data.get("type") != "roster":
                original = sum(r[4] for r in records if r[6]=="结算发放")
                changes = sum(r[4] for r in records if r[6]=="申诉调整")
                preview.update(original=original, changes=changes, net=original+changes,
                               activity_title=f"{title} · 结算净额 {original+changes} 分")
            return ok(preview)
        v2.verify(token, state)

        def log():
            v2.audit(db, "export", "activity" if id else "settlements", id or g.user["id"],
                     {"count": len(records), "type": data.get("type", "points")})
            return {"count": len(records)}

        v2.once(db, "export", state, log)
    book = Workbook()
    sheet = book.active
    sheet.title = "名单" if data.get("type") == "roster" else "积分"
    sheet.append(fields)
    for index, row in enumerate(records, 2):
        for col, value in enumerate(row, 1):
            cell = sheet.cell(index, col, value)
            if isinstance(value, str):
                cell.data_type = "s"
    if data.get("type") != "roster":
        summary = book.create_sheet("按场次核对")
        summary.append(["活动编号","活动","结算时间","原发积分","调整积分","净积分"])
        batches = {}
        for record in records:
            aid = record[9]
            batch = batches.setdefault(aid, [aid, record[0], record[8], 0, 0, 0])
            batch[3 if record[6]=="结算发放" else 4] += record[4]
            batch[5] += record[4]
        for batch in batches.values():
            summary.append(batch)
            summary.cell(summary.max_row,2).data_type = "s"
        for col in ("B","C"):
            summary.column_dimensions[col].width = 30
        for col in ("A","F","I"):
            sheet.column_dimensions[col].width = 26
        summary.freeze_panes = "A2"
    sheet.freeze_panes = "A2"
    stream = BytesIO()
    book.save(stream)
    stream.seek(0)
    return send_file(stream, download_name=sheet.title + ".xlsx", as_attachment=True)
