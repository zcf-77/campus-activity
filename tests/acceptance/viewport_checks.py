from threading import Thread
from time import sleep
import pytest
from selenium.webdriver.common.keys import Keys
from werkzeug.serving import make_server
from tests.conftest import app, load_snapshot, set_clock, PASSWORD
from tests.e2e.conftest import browser
from tests.e2e.test_flows import Page
from tests.support import FORM, scalar


@pytest.fixture
def desktop(app,browser):
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    browser.delete_all_cookies()
    browser.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",
        dict(width=1366,height=768,deviceScaleFactor=1,mobile=False))
    try:
        yield Page(browser,f"http://127.0.0.1:{server.server_port}")
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_Q192(app,desktop):
    load_snapshot(app,"D0")
    p=desktop
    p.login("stu01")
    p.find(".agenda a[href='/activities']").click()
    p.find("input[name=q]").send_keys("不存在",Keys.ENTER)
    p.wait.until(lambda d:"q=" in d.current_url)
    p.find(".student-filter a[href='/activities']").click()
    assert p.find("input[name=q]").get_property("value")==""
    p.go("/me/registrations")
    assert "暂无报名记录" in p.find("main").text
    p.find("main a[href='/activities']").click()
    assert p.driver.current_url.endswith("/activities")


def test_Q196(app,desktop):
    load_snapshot(app,"D3")
    set_clock(app,"26 14:30:00")
    p=desktop
    p.login("stu28")
    p.go("/me/registrations")
    trigger=p.find("[data-ticket=makeup]")
    trigger.send_keys(Keys.ENTER)
    field=p.find("#participation-request textarea")
    assert p.driver.switch_to.active_element == field
    field.send_keys(Keys.ESCAPE)
    p.wait.until(lambda d:d.switch_to.active_element==trigger)
    trigger.send_keys(Keys.ENTER)
    field.send_keys("请核实到场记录")
    p.find("#participation-request button.s").send_keys(Keys.ENTER)
    p.wait.until(lambda d:d.current_url.endswith("/me/tickets"))
    assert "请核实到场记录" in p.find("main").text


def test_Q189(app,desktop):
    load_snapshot(app,"D0")
    p=desktop
    p.login("admin01")
    p.go("/admin/activities/new")
    p.click("activities-help")
    p.fill(dict(FORM,start_at="2026-12-25T23:50",end_at="2026-12-26T00:20",
                reg_end="2026-12-25T21:50",checkin_start="2026-12-25T23:50",
                checkin_end="2026-12-26T00:20"))
    p.click("activities-publish")
    text=p.find("#review").text
    assert "2026-12-25 23:50" in text and "2026-12-26 00:20" in text
    p.field("activities-confirm").send_keys(Keys.ESCAPE)
    p.wait.until(lambda d:d.switch_to.active_element==p.field("activities-publish"))
    assert scalar(app,"SELECT COUNT(*) FROM activities WHERE status='published'")==0


def test_Q189_list(app,desktop):
    load_snapshot(app,"D5")
    p=desktop
    p.login("admin01")
    p.go("/admin/activities/26")
    p.click("points-preview")
    p.field("points-confirm")
    assert p.driver.execute_script("return [...document.querySelectorAll('dialog[open] *')].some(el=>el.scrollHeight>el.clientHeight && /auto|scroll/.test(getComputedStyle(el).overflowY))")
    p.field("points-confirm").send_keys(Keys.ESCAPE)
    p.wait.until(lambda d:d.switch_to.active_element==p.field("points-preview"))
    assert scalar(app,"SELECT count(*) FROM point_records")==0


def test_Q197(app,desktop):
    load_snapshot(app,"D0")
    p=desktop
    p.login("stu01")
    p.go("/me/profile")
    p.find("[data-open=contact]").click()
    field=p.find("#contact [name=email]")
    field.send_keys("offline@example.org")
    p.find("#contact [name=current_password]").send_keys(PASSWORD)
    d=p.driver
    def network(state):
        d.execute_cdp_cmd("Network.emulateNetworkConditions",dict(offline=state,latency=0,downloadThroughput=-1,uploadThroughput=-1))
    d.execute_cdp_cmd("Network.enable",{})
    try:
        network(True)
        p.find("#contact .s").click()
        assert p.find("#contact [role=alert]").text
        assert field.get_property("value")=="offline@example.org"
    finally:
        network(False)
    p.find("#contact .s").click()
    p.contains("feedback","已保存")
    assert scalar(app,"SELECT email FROM users WHERE id=3")=="offline@example.org"


def test_Q193(app,desktop):
    load_snapshot(app,"D1")
    p=desktop
    p.login("stu01")
    d=p.driver
    d.execute_script('''
    window.reads=0;window.timers=new Set();
    const original=window.fetch, later=window.setTimeout, cancel=window.clearTimeout;
    window.fetch=(url,opt)=>{if(url==='/api/me/messages') reads++; return original(url,opt)};
    window.setTimeout=(fn,ms,...args)=>{const id=later(fn,ms,...args);if(ms===60000) timers.add(id);return id};
    window.clearTimeout=id=>{timers.delete(id);cancel(id)};
    ''')
    first=d.current_window_handle
    d.switch_to.new_window("tab")
    second=d.current_window_handle
    for i in range(1,6):
        d.switch_to.window(first)
        p.wait.until(lambda dr:dr.execute_script("return timers.size===1"))
        assert d.execute_script("return reads")==i
        d.switch_to.window(second)
    d.close()
    d.switch_to.window(first)
    d.delete_all_cookies()
    d.execute_script('document.dispatchEvent(new Event("visibilitychange"))')
    p.wait.until(lambda dr:dr.current_url.endswith("/login") or dr.execute_script("return typeof timers!=='undefined' && timers.size===0"))
    sleep(.4)
    if not d.current_url.endswith("/login"):
        assert d.execute_script("return timers.size")==0
