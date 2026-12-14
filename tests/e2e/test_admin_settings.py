from tests.e2e.test_flows import Page
from tests.integration.test_settings_v3 import admin
from tests.support import scalar


def test_demo_switch(browser, live, app):
    admin(app)
    browser.delete_all_cookies()
    p = Page(browser, live)
    p.login("admin01")
    p.go("/admin/settings")
    p.find('a[href="/admin/settings?tab=settings"]').click()
    switch = p.find('input[name="demo"]')
    old = switch.is_selected()
    switch.click()
    p.find("#system-settings button").click()
    p.wait.until(lambda _: scalar(app, "SELECT COUNT(*) FROM system_settings") == 1)
    p.go("/admin/settings?tab=settings")
    assert p.find('input[name="demo"]').is_selected() != old
    p.logout()
