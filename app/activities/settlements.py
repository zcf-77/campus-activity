from flask import g, render_template, request

from app.common import clock
from app.common.access import require
from app.common.errors import BusinessError
from app.db import get_db
from app.checkins.requests import deadline
from app.points.service import pending
from . import bp
from .routes import _all, _date, _paginate, _positive


@bp.get("/admin/settlements")
@require("admin")
def settlements():
    args = request.args
    if args.keys() - {"status", "activity_id", "from_date", "to_date", "page", "gate"}:
        raise BusinessError("REQ01")
    status = args.get("status", "pending")
    start, end = _date("from_date"), _date("to_date")
    if status not in ("pending", "settled") or (end and end < start):
        raise BusinessError("REQ04")
    gate = args.get("gate", "")
    if gate and (status != "pending" or gate not in ("ready","waiting","blocked")):
        raise BusinessError("REQ04")
    number = _positive("activity_id") if args.get("activity_id") else None
    now = clock.now()
    rows = _all(now)
    if number and not any(a["id"] == number for a in rows):
        raise BusinessError("RES01")
    field = "end_at" if status == "pending" else "settled_at"
    options = sorted((a for a in rows if a["stage"] == status), key=lambda a: (a[field], a["id"]),
                     reverse=status == "settled")
    matches = [a for a in options if (not number or number == a["id"]) and
               start <= a[field][:10] and (not end or a[field][:10] <= end)]
    upcoming = [clock.next_boundary(rows, now)]
    if status == "pending":
        for a in matches:
            a["eligible_at"] = deadline(a["end_at"])
            a["pending_tickets"] = pending(get_db(), a["id"])
            if a["eligible_at"] > now:
                upcoming.append(a["eligible_at"])
            a["gate"] = "blocked" if a["pending_tickets"] else ("waiting" if a["eligible_at"] > now else "ready")
        if gate:
            matches = [a for a in matches if a["gate"] == gate]
    if status == "settled":
        ledger = dict(get_db().execute("""
            SELECT a.id, SUM(p.amount) FROM activities a
              JOIN registrations r ON r.activity_id=a.id
              JOIN checkins c ON c.registration_id=r.id
              JOIN point_records p ON p.checkin_id=c.id
             WHERE a.owner_id=? AND a.status='settled' GROUP BY a.id
        """, (g.user["id"],)))
        adjustments = [dict(r) for r in get_db().execute("""
            SELECT p.activity_id, p.ticket_id,p.amount,p.credited_at,u.name
            FROM credit_ledger p JOIN activities a ON p.activity_id=a.id
            JOIN users u ON u.id=p.student_id
            WHERE a.owner_id=? AND p.kind='adjustment'
            ORDER BY p.credited_at DESC, p.id DESC
        """, (g.user["id"],))]
        for a in matches:
            a["total"] = ledger.get(a["id"], 0)
            a["changes"] = [e for e in adjustments if e["activity_id"] == a["id"]]
            a["net"] = a["total"] + sum(e["amount"] for e in a["changes"])
    return render_template("points/management.html", status=status, activities=options,
                           selected=number, server_now=now, boundary=min(filter(None, upcoming), default=""),
                           **_paginate(matches))
