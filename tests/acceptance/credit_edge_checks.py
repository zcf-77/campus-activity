"""在本机动态端口记录真实页面的签到及结算行为。"""
from threading import Thread
from time import monotonic

import pytest
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait
from werkzeug.serving import make_server

from tests.conftest import app, load_snapshot, set_clock
from tests.e2e.conftest import edge
from tests.e2e.test_flows import Page
from tests.support import CHECK, VALID, CODE, client, payload, post, scalar
from credit_full_checks import d4, d5, count


@pytest.fixture(scope="module")
def driver():
    session=edge()
    try:
        yield session
    finally:
        session.quit()


@pytest.fixture
def p(app,driver):
    server=make_server("127.0.0.1",0,app,threaded=True)
    thread=Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        yield Page(driver,f"http://127.0.0.1:{server.server_port}")
    finally:
        driver.delete_all_cookies()
        server.shutdown()
        thread.join()
        server.server_close()


def test_q082(app,p):
    owner,student=d4(app)
    set_clock(app,"26 14:29:58")
    p.login("admin01")
    p.go("/admin/attendance?activity_id=26")
    p.click("checkins-display")
    code=p.field("checkins-current")
    set_clock(app,"26 14:30:00")
    payload(post(student,CHECK,VALID),409,"CHK03")
    payload(owner.get(CODE),409,"ACT08")
    p.wait.until(ec.staleness_of(code))
    assert not p.driver.find_elements("css selector","[data-display]")
    assert count(app)==27


def test_q099(app,p):
    _,student=d4(app)
    p.login("admin01")
    p.go("/admin/attendance?activity_id=26")
    p.click("activities-next")
    assert "page=2" in p.driver.current_url
    p.click("checkins-display")
    p.find("[data-project]").click()
    modal=p.find("#display-dialog.projecting")
    assert "27 / 30" in modal.text
    payload(post(student,CHECK,VALID),201)
    start=monotonic()
    WebDriverWait(p.driver,12,poll_frequency=.2).until(lambda d:"28 / 30" in modal.text)
    assert monotonic()-start<12
    assert "测试学生" not in modal.text and "stu28" not in modal.text
    p.find("[data-project]").click()
    p.wait.until(ec.staleness_of(modal))
    assert "page=2" in p.driver.current_url and len(p.driver.find_elements("css selector",".roster tbody tr"))==10


def test_q100(app,p):
    d4(app)
    p.login("stu28")
    p.go("/activities/26")
    p.driver.execute_script("""
      const fetchOriginal=window.fetch.bind(window);
      sessionStorage.setItem("creditTrace","");
      window.fetch=async (url,options)=>{
        if(String(url).includes("/receipts/")) sessionStorage.creditTrace+="receipt;";
        const response=await fetchOriginal(url,options);
        if(options?.method==="POST" && response.url.endsWith("/checkins")){
          sessionStorage.creditTrace+="committed;";
          await new Promise(resolve=>setTimeout(resolve,10100));
          throw new TypeError("lost response");
        }
        return response;
      };
    """)
    p.click("checkins-open")
    start=monotonic()
    p.field("checkins-code").send_keys("021486",Keys.ENTER)
    WebDriverWait(p.driver,16).until(ec.text_to_be_present_in_element(
        ("css selector","[data-testid=registrations-state]"),"已签到"))
    assert monotonic()-start>=10
    assert p.driver.execute_script("return sessionStorage.creditTrace")=="committed;receipt;"
    assert count(app)==28


def test_q102(app,p):
    d5(app)
    p.login("admin01")
    p.go("/admin/settlements")
    p.click("points-preview")
    p.find("dialog[open] details summary").click()
    assert len(p.driver.find_elements("css selector","dialog[open] ol li"))==28
    text=p.find("#batch-summary").text
    assert "现场 27 人" in text and "补签 1 人" in text
    p.find("dialog[open] .actions [data-close]").click()
    assert count(app,"point_records")==count(app,"settlements")==0
    p.click("points-preview")
    p.driver.execute_script("arguments[0].click();arguments[0].click()",p.field("points-confirm"))
    p.field("points-receipt")
    assert count(app,"settlements")==1 and count(app,"point_records")==28
    assert scalar(app,"SELECT sum(amount) FROM point_records")==56


def test_q103(app,p):
    load_snapshot(app,"D7")
    p.login("admin01")
    p.go("/admin/settlements")
    p.click("points-preview")
    assert "无人有效签到" in p.find("dialog[open] [data-empty]").text
    p.click("points-confirm")
    p.field("points-receipt")
    p.driver.refresh()
    p.click("points-receipt")
    assert p.find("dialog[open] [data-value=count]").text=="0 人"
    assert p.find("dialog[open] [data-value=total]").text=="0 分"
    assert scalar(app,"SELECT settled_at FROM activities")=="2026-12-27 16:00:00"
    assert not count(app,"point_records")
    assert not scalar(app,"SELECT count(*) FROM notifications WHERE event_key LIKE 'credit:%'")
