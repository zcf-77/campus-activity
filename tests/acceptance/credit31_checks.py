"""V3.1 学生积分、申请与管理闭环。"""
from selenium.webdriver.support.ui import Select

from tests.conftest import app, load_snapshot
from tests.support import client, page, payload, post
from credit_checks import adjustment, ticket, decide
from credit_edge_checks import driver, p


def test_points_overview_and_filters(app):
    c = client(app,"D4","S01")
    text = page(c,"/me/points?status=pending")
    assert "待结算" in text and "预计 2 分" in text and 'data-testid="points-total">0<' in text
    assert "暂无符合条件" in page(c,"/me/points?status=credited")
    tid = ticket(app)
    text = page(client(app,user="S28"),"/me/points?status=pending")
    assert "补签审核中" in text and f"/me/tickets?id={tid}" in text
    absent = client(app,"D6","S29")
    text = page(absent,"/me/points?status=uncredited")
    assert "未签到" in text and "积分申诉" in text
    assert "暂无符合条件" in page(client(app),"/me/points?status=uncredited")
    tid,owner,url,data = adjustment(app)
    c = client(app)
    assert "申诉中" in page(c,"/me/points")
    payload(post(owner,url+"/decision",data))
    text = page(c,"/me/points?status=adjustment&q=培训&period=1m")
    assert "-1 分" in text and 'data-testid="points-total">1<' in text and "已调整" in text
    assert "暂无符合条件" in page(c,"/me/points?q=不存在")
    assert c.get("/me/points?period=invalid").status_code==422


def test_points_desktop_filter(app,p):
    load_snapshot(app,"D6")
    p.login("stu01")
    p.go("/me/points")
    assert p.field("points-total").text=="7"
    Select(p.find("select[name=period]")).select_by_value("term")
    p.wait.until(lambda d:"period=term" in d.current_url)
    p.find(".credit-dates summary").click()
    assert p.find("input[name=from_date]").is_enabled()
    p.find(".credit-dates summary").click()
    p.driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",
        dict(width=1024,height=768,deviceScaleFactor=1,mobile=False))
    try:
        assert p.driver.execute_script("return document.documentElement.scrollWidth<=innerWidth")
        p.find(".credit-entry [data-ticket]").click()
        assert "积分申诉" in p.find("#participation-dialog h3").text
    finally:
        p.driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",
            dict(width=1440,height=900,deviceScaleFactor=1,mobile=False))


def test_application_filters(app):
    tid = ticket(app)
    student = client(app,user="S28")
    base = "/me/tickets?activity_id=26&kind=makeup&q=培训"
    assert "签到时断网" in page(student,base+"&state=open")
    assert "暂无相关申请" in page(client(app),base)
    assert "暂无相关申请" in page(student,"/me/tickets?q=其他")
    payload(decide(app,tid,"supplement","请补充到场时间"))
    text=page(student,"/me/tickets?state=supplement")
    assert "补充截止 2026-12-27 14:30:00" in text and "请补充到场时间" in text
    assert "提交申请" in text and "要求补充" in text
    assert student.get("/me/tickets?state=bad").status_code==422
    c=client(app,"D6")
    assert "社区服务" not in page(c,"/me/points?activity_id=26")


def test_admin_permission_modal(app,p):
    load_snapshot(app,"D0")
    p.login("admin02")
    p.go("/me/tickets")
    p.find("[data-open=apply-permission]").click()
    Select(p.find("#apply [name=capability]")).select_by_value("school")
    assert not p.driver.find_element("css selector","#apply [name=scope]").is_displayed()
    p.find("#apply [name=reason]").send_keys("跨学院活动协调")
    p.find("#apply .s").click()
    p.wait.until(lambda d:"/me/tickets?id=" in d.current_url)
    assert "校级管理" in p.find(".ticket-card").text
    assert "提交申请" in p.find(".ticket-trace ol").text
    Select(p.find("select[name=kind]")).select_by_value("makeup")
    p.wait.until(lambda d:"kind=makeup" in d.current_url)
    assert "暂无相关申请" in p.find("main").text


def test_supplement_renews_attention_and_search(app):
    from app.inbox.reminders import scan
    from tests.conftest import set_clock
    from tests.support import scalar
    from credit_full_checks import db_exec
    tid = ticket(app)
    db_exec(app, "UPDATE users SET college='甲院',student_no='001028' WHERE id=30")
    owner = client(app,user="M1")
    queue = "/api/admin/reviews"
    def items(query):
        return payload(owner.get(queue + "?" + query))["items"]
    assert items("tab=mine&college=甲院&q=001028&from_date=2026-12-26")[0]["id"]==tid
    assert not items("tab=closed") and not items("college=乙院") and not items("from_date=2026-12-27")
    set_clock(app,"27 14:31:00")
    with app.app_context():
        scan()
    payload(decide(app,tid,"supplement","说明具体时间"))
    assert not items("tab=mine") and items("tab=supplement")[0]["id"]==tid
    set_clock(app,"27 18:00:00")
    payload(post(client(app,user="S28"),f"/api/me/tickets/{tid}/supplement",dict(version=2,reason="14点入场")))
    assert items("tab=mine&q=测试学生28")[0]["id"]==tid
    assert scalar(app,"SELECT count(*) FROM notifications WHERE event_key LIKE 'ticket:provide:%'")==1
    set_clock(app,"28 17:59:59")
    with app.app_context():
        scan()
    assert scalar(app,"SELECT count(*) FROM notifications WHERE event_key LIKE 'ticket:alert:%'")==1
    set_clock(app,"28 18:00:00")
    with app.app_context():
        scan()
        scan()
    assert scalar(app,"SELECT count(*) FROM notifications WHERE event_key LIKE 'ticket:alert:%'")==2
    payload(decide(app,tid,"approve","核实到场",3))
    assert items("tab=closed&q=培训")[0]["state"]=="approved"


def test_reassign_after_revocation(app):
    from tests.support import TOKEN, scalar
    from credit_full_checks import supervisor
    tid = ticket(app)
    manager = supervisor(app,4,"school")
    system = supervisor(app,5,"system")
    owner = client(app,user="M1")
    url=f"/api/admin/reviews/{tid}"
    payload(post(manager,url+"/claim",dict(version=1)))
    assert not payload(owner.get("/api/admin/reviews?tab=mine"))["items"]
    gid=scalar(app,"SELECT id FROM grants WHERE user_id=104")
    payload(system.delete(f"/api/admin/grants/{gid}",json={},headers={"X-CSRF-Token":TOKEN}))
    assert scalar(app,"SELECT assignee_id FROM tickets WHERE id=?",(tid,)) is None
    assert scalar(app,"SELECT count(*) FROM notifications WHERE event_key LIKE 'ticket:release:%'")==1
    assert payload(owner.get("/api/admin/reviews?tab=mine"))["items"][0]["version"]==3
    payload(post(manager,url+"/decision",dict(version=2,action="approve")),404,"RES01")
    payload(decide(app,tid,"approve","已接回",3))


def test_lapsed_makeup_does_not_block_settlement(app):
    from tests.support import SETTLE, scalar
    from tests.conftest import set_clock
    tid = ticket(app)
    payload(decide(app,tid,"supplement","说明"))
    owner = client(app,user="M1")
    set_clock(app,"26 16:01:00")
    html = page(owner,"/admin/settlements?status=pending&gate=blocked")
    assert f"/admin/reviews?id={tid}" in html and "activity_id=26&amp;kind=makeup&amp;state=open" in html
    set_clock(app,"27 16:00:00")
    assert payload(owner.get(SETTLE))["count"]==27
    assert scalar(app,"SELECT state FROM tickets")=="expired"
    assert "志愿服务培训" in page(owner,"/admin/settlements?gate=ready")
    assert "暂无待结算活动" in page(owner,"/admin/settlements?gate=blocked")
    assert payload(post(owner,SETTLE))["total"]==54


def test_approval_queue_from_blocked_event(app,p):
    from tests.conftest import set_clock
    tid = ticket(app)
    set_clock(app,"27 16:00:00")
    p.login("admin01")
    p.go("/admin/settlements?gate=blocked")
    p.find("td a[href*='kind=makeup']").click()
    assert f"#{tid}" in p.find(".ticket-card").text
    p.find("[name=comment]").send_keys("现场已核实")
    p.find("[value=approve]").click()
    p.wait.until(lambda d: "暂无相关申请" in d.find_element("css selector","main").text)
    assert "返回积分管理" in p.find("main").text
    p.find("[href*='tab=closed']").click()
    assert "已通过" in p.find(".ticket-badge").text


def test_adjustment_follows_original_batch_date(app):
    from io import BytesIO
    from openpyxl import load_workbook
    from tests.conftest import set_clock
    from tests.support import SETTLE
    tid,manager,url,data = adjustment(app)
    endpoint="/api/admin/settlements/export"
    day=dict(from_date="2026-12-27",to_date="2026-12-27")
    set_clock(app,"29 12:00:00")
    preview=payload(post(manager,endpoint+"-preview",day))
    assert preview["net"]==56
    refreshed=payload(post(manager,url+"/adjustment-preview",dict(target=1,comment=data["comment"])))
    payload(post(manager,url+"/decision",dict(data,preview_token=refreshed["preview_token"])))
    payload(post(manager,endpoint,dict(day,preview_token=preview["preview_token"])),409,"REV02")
    updated=payload(post(manager,endpoint+"-preview",day))
    assert (updated["original"],updated["changes"],updated["net"])==(56,-1,55)
    receipt=payload(manager.get(SETTLE))
    assert receipt["net_total"]==55 and receipt["adjustments"][0]["ticket_id"]==tid
    report=post(manager,endpoint,dict(day,preview_token=updated["preview_token"]))
    assert report.status_code==200
    book=load_workbook(BytesIO(report.data))
    entries=list(book.active.values)[1:]
    assert len(entries)==29 and sum(r[4] for r in entries)==55
    assert entries[0][5].startswith("2026-12-29") and entries[0][8].startswith("2026-12-27")
    assert list(book["按场次核对"].values)[1][3:]==(56,-1,55)
    after=dict(from_date="2026-12-29",to_date="2026-12-29")
    assert post(manager,endpoint+"-preview",after).json["code"]=="EXP01"
    assert "净额 55 分" in page(manager,"/admin/settlements?status=settled&from_date=2026-12-27&to_date=2026-12-27")


def test_receipt_browser(app,p):
    tid,manager,url,data=adjustment(app)
    payload(post(manager,url+"/decision",data))
    p.login("admin01")
    p.go("/admin/settlements?status=settled&activity_id=26")
    p.click("points-receipt")
    assert "净额 55 分" in p.find("#batch-summary").text
    p.find("dialog[open] details summary").click()
    link=p.find(f"dialog[open] a[href='/admin/reviews?id={tid}']")
    assert "申诉" in link.text
    p.find("#export-batch").click()
    assert "结算净额 55 分" in p.find("dialog[open] p").text
    p.find("dialog[open] [value=cancel]").click()
