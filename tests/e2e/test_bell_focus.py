from selenium.webdriver.support import expected_conditions as ec

from app.common.v2 import notify
from app.db import transaction
from tests.conftest import load_snapshot
from tests.e2e.test_flows import Page


def test_bell_focus_after_tab_switch_and_withdrawal(app, browser, live):
    load_snapshot(app, "D0")

    def send(index):
        return notify(db, "system", f"消息 {index}", "内容", [3], f"focus:{index}")

    with app.app_context(), transaction() as db:
        send(1)
        second = send(2)
        send(3)

    page = Page(browser, live)
    browser.delete_all_cookies()
    page.login("stu01")
    page.find("#bell-toggle").click()
    page.wait.until(lambda d: d.execute_script("""
        return !document.querySelector('#bell-retry').disabled &&
               document.querySelectorAll('#bell-items button').length >= 3;
    """))
    target = page.find("#bell-items button:nth-child(2)")
    assert target.text.startswith("消息 2")
    browser.execute_script("arguments[0].focus()", target)
    original = browser.current_window_handle
    browser.switch_to.new_window("tab")
    try:
        with app.app_context(), transaction() as db:
            send(4)
    finally:
        browser.close()
        browser.switch_to.window(original)
    page.wait.until(ec.staleness_of(target))
    assert browser.switch_to.active_element.text.startswith("消息 2")
    assert browser.execute_script("return document.activeElement.matches('#bell-items button:nth-child(3)')")

    before = browser.switch_to.active_element
    with app.app_context(), transaction() as db:
        db.execute("UPDATE notifications SET withdrawn_at=sent_at WHERE id=?", (second,))
    browser.execute_script("document.dispatchEvent(new Event('inbox:changed'))")
    page.wait.until(ec.staleness_of(before))
    assert browser.execute_script("return document.activeElement.matches('#bell-items button:enabled')")
    assert not browser.switch_to.active_element.text.startswith("消息 2")
