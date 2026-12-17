from app.db import transaction
from tests.conftest import TITLES, add_activity
from tests.support import client, page


def test_period_filters_and_conflict(app):
    c = client(app, "L")
    assert TITLES[26] in page(c, "/activities?period=today&location=综合楼")
    assert TITLES[26] not in page(c, "/activities?period=tomorrow")
    assert TITLES[26] not in page(c, "/activities?period=next_week")
    assert TITLES[26] not in page(c, "/activities?period=week&location=报告厅")
    assert TITLES[26] in page(c, "/activities?period=week")
    assert "讲座交流会" in page(c, "/activities/26?from=list&period=week&location=综合楼")
    assert c.get("/activities?period=invalid").status_code == 422


def test_due_drilldown(app):
    c = client(app, "D3")
    with app.app_context(), transaction() as db:
        add_activity(db, 28)
        db.execute("""INSERT INTO registrations(activity_id,student_id,registered_at)
                      VALUES (28,3,'2026-12-25 10:00:00')""")
        db.execute("UPDATE activities SET checkin_start='2026-12-26 14:10:00' WHERE id=28")
    assert "status=due" in page(c, "/home")
    html = page(c, "/me/registrations?status=due")
    assert TITLES[26] in html and TITLES[28] not in html
    assert TITLES[28] in page(c, "/me/registrations?status=active")


def test_my_status_and_specific_queue_target(app):
    c=client(app,"D3","S31")
    with app.app_context(), transaction() as db:
        db.execute("UPDATE activities SET wait_enabled=1")
        db.execute("""INSERT INTO waitlist(activity_id,student_id,joined_at,state)
                      VALUES(26,33,'2026-12-26 11:00:00','expired')""")
    path="/me/registrations?status=queue&activity_id=26"
    assert "候补已过期" in page(c,path)
    assert client(app,user="S32").get(path).status_code==404
    assert TITLES[26] in page(client(app,"D6","S30"),"/me/registrations?status=uncredited")
    assert TITLES[26] not in page(client(app),"/me/registrations?status=uncredited")


def test_role_inbox_and_scoped_unread(app):
    from app.common.v2 import notify
    from tests.support import payload
    c=client(app,"D1","S02")
    m=client(app,user="M1")
    with app.app_context(), transaction() as db:
        first=notify(db,"campus","学院活动","学院安排",[4],"notice:1",scope="甲院")
        second=notify(db,"system","现场核对","查看名单",[1],"full:26",26)
    assert "学院通知" in page(c,"/home")
    root="/api/me/messages"
    assert payload(c.get(root+"?kind=college"))["filtered_unread"]==1
    assert payload(c.get(root+"?kind=campus"))["filtered_unread"]==0
    assert payload(c.get(f"{root}/{first}"))["kind"]=="college"
    assert payload(m.get(f"{root}/{second}"))["url"]=="/admin/attendance?activity_id=26"
    assert "现场核对" in page(m,"/admin/messages")
    assert c.get("/admin/messages").status_code==403


def test_cancelled_waiter_message_has_destination(app):
    from tests.acceptance.activity_checks import API, cancel_request, lineup
    from tests.support import post, payload, scalar
    c, waiter, _, owner=lineup(app)
    payload(post(owner, API+"/cancel", cancel_request(owner)))
    number=scalar(app,"SELECT id FROM notifications WHERE event_key='activity-cancel:26'")
    url=payload(waiter.get(f"/api/me/messages/{number}"))["url"]
    assert "取消原因" in page(waiter,url)


def test_dashboard_has_separate_settlement_gates(app):
    from tests.conftest import set_clock
    c=client(app,"D4","M1")
    set_clock(app,"26 16:30:00")
    assert "gate=waiting" in page(c,"/admin")
    with app.app_context(), transaction() as db:
        db.execute("INSERT INTO tickets(kind,applicant_id,activity_id,state) VALUES('makeup',3,26,'pending')")
    home=page(c,"/admin")
    assert "gate=blocked" in home and "gate=waiting" not in home
    assert "activity_id=26&amp;kind=makeup" in home


def test_capacity_preview_and_candidate_notifications(app):
    from tests.integration.test_queue_v3 import full
    from tests.acceptance.activity_checks import preview
    from tests.support import payload, post
    c, first, second=full(app)
    payload(post(first,"/api/activities/26/waitlist"))
    m=client(app,user="M1")
    result=payload(preview(m,location="新地点",capacity="33"))
    assert (result["registered"],result["queued"],result["affected_count"]) == (30,1,31)
    assert (result["previous_capacity"],result["capacity"]) == (30,33)


def test_ledger_in_rosters(app):
    from tests.integration.test_appeal_v3 import review, submit
    from tests.support import payload, scalar

    student = client(app, "D6")
    admin = client(app, user="M1")
    original = scalar(app, "SELECT id FROM credit_ledger WHERE activity_id=26 AND student_id=3")
    review(admin, submit(student, 3, original), 2, 0)
    review(admin, submit(client(app, user="S29"), 31), 0, 1)
    rows = payload(admin.get("/api/admin/activities/26/attendance"))["members"]
    assert any(r["original"] == 2 and r["adjustment"] == -2 and r["amount"] == 0 for r in rows)
    assert any(not r["checked_at"] and r["adjustment"] == r["amount"] == 1 for r in rows)
    for path in ("/admin/activities/26?tab=roster", "/admin/attendance?activity_id=26"):
        html = page(admin, path)
        assert "净额 55 分" in html and "净额 0 分" in html and "调整 -2" in html


def test_notice_history_visibility(app):
    from tests.integration.test_delivery_boundaries import publish
    from tests.integration.test_notices_v2 import DATA, ROOT
    from tests.support import payload, post

    admin = client(app, "D1", "M1")
    nid = publish(admin, dict(DATA, scope="selected", students=["stu02"], pinned=True))["id"]
    publish(admin, dict(DATA, scope="promo", title="宣传", body="还有余位"))
    path = "/admin/activities/26?tab=notices"
    html = page(admin, path)
    assert "指定学生" in html and "活动宣传" in html and "已置顶" in html
    target = f"/admin/notices?notice_id={nid}"
    assert client(app, user="M2").get(target).status_code == 404
    assert admin.get(target + "&compose=1").status_code == 422
    assert f'data-record="{nid}"' in page(admin, target)
    payload(post(admin, f"{ROOT}/{nid}/withdraw"))
    html = page(admin, path)
    assert "已撤回" in html and DATA["body"] not in html
    assert payload(admin.get(f"{ROOT}/{nid}"))["body"] is None


def test_schedule_filter_by_activity(app):
    from tests.integration.test_notices_v2 import DATA, ROOT
    from tests.support import payload, post

    admin = client(app, "D1", "M1")
    pid = payload(post(admin, ROOT+"/drafts", DATA))["plan_id"]
    payload(post(admin, ROOT+"/drafts", dict(kind="campus", title="全校草稿")))
    html = page(admin, "/admin/notices?activity_id=26")
    assert f'id="plan-{pid}"' in html and "全校草稿" not in html
    assert "全校草稿" in page(admin, "/admin/notices")


def test_nudge_deep_link(app):
    from tests.integration.test_delivery_boundaries import publish
    from tests.integration.test_notices_v2 import DATA, ROOT
    from tests.support import payload, post, scalar

    admin = client(app, "D1", "M1")
    nid = publish(admin, DATA)["id"]
    payload(post(admin, f"{ROOT}/{nid}/remind"))
    student = client(app, user="S02")
    reminder = scalar(app, "SELECT id FROM notifications WHERE event_key LIKE 'nudge:%'")
    link = payload(student.get(f"/api/me/messages/{reminder}"))["url"]
    assert link == f"/me/messages?notice_id={nid}"
    assert f'data-selected="{nid}"' in page(student, link)
    payload(post(admin, f"{ROOT}/{nid}/withdraw"))
    assert student.get(link).status_code == 404
