"""V3.1 学生积分、申请与管理闭环。"""
from selenium.webdriver.support.ui import Select

from tests.conftest import app, load_snapshot
from tests.support import client, page, payload, post
from credit_checks import adjustment, ticket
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
