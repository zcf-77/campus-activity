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


def test_points_mobile_filter(app,p):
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
        dict(width=390,height=844,deviceScaleFactor=1,mobile=True))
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
