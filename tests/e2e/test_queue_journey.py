"""从学生候补到递补确认，及两位管理员的交接操作。"""
from selenium.webdriver.support.ui import Select

from app.db import transaction
from tests.conftest import load_snapshot, set_clock
from tests.e2e.test_flows import Page
from tests.support import scalar


def test_wait_and_confirm(browser, live, app):
    load_snapshot(app, "D3")
    set_clock(app, "26 11:00:00")
    with app.app_context(), transaction() as db:
        db.execute("UPDATE activities SET wait_enabled=1 WHERE id=26")
    browser.delete_all_cookies()
    p = Page(browser, live)
    p.login("stu31")
    p.go("/activities/26")
    p.find("[data-queue]").click()
    p.contains("registrations-state", "候补第 1 位")
    p.logout()
    p.login("stu01")
    p.go("/activities/26")
    p.find("[data-withdraw]").click()
    p.find("#confirm-withdraw").click()
    p.contains("registrations-state", "可候补")
    p.logout()
    p.login("stu31")
    p.find("a[href='/activities/26?from=home']").click()
    p.find("[data-hold]").click()
    p.contains("registrations-state", "已报名")
    assert scalar(app, "SELECT COUNT(*) FROM registrations WHERE withdrawn_at IS NULL") == 30
    assert scalar(app, "SELECT state FROM waitlist") == "confirmed"
    p.logout()


def test_transfer(browser, live, app):
    load_snapshot(app, "D1")
    browser.delete_all_cookies()
    p = Page(browser, live)
    p.login("admin01")
    p.go("/admin/activities/26?tab=team")
    Select(p.find("#handoff select")).select_by_value("2")
    p.find("#handoff textarea").send_keys("负责人轮岗")
    p.find("#handoff button").click()
    p.find("[data-transfer][value=withdraw]")
    p.logout()
    p.login("admin02")
    p.find("[data-transfer][value=accept]").click()
    p.wait.until(lambda _: scalar(app, "SELECT owner_id FROM activities WHERE id=26") == 2)
    p.go("/admin/activities/26")
    p.field("activities-edit")
    assert scalar(app, "SELECT COUNT(*) FROM registrations WHERE withdrawn_at IS NULL") == 18
    p.logout()


def test_desktop_makeup_entry(browser, live, app):
    load_snapshot(app, "D3")
    set_clock(app, "26 14:35:00")
    browser.delete_all_cookies()
    p = Page(browser, live)
    p.login("stu01")
    try:
        browser.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",
                                dict(width=1024, height=768, deviceScaleFactor=1, mobile=False))
        for path in ("/activities/26", "/me/registrations"):
            p.go(path)
            assert browser.execute_script("return document.documentElement.scrollWidth <= innerWidth")
            button = p.find("[data-ticket='makeup']")
            assert button.text == "申请补签"
            button.click()
            p.find("#participation-request textarea")
            assert "申请补签" in p.find("#participation-request h3").text
    finally:
        browser.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",
                                dict(width=1440, height=900, deviceScaleFactor=1, mobile=False))
        browser.delete_all_cookies()
