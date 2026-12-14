from selenium.webdriver.support import expected_conditions as ec

from tests.conftest import load_snapshot
from tests.e2e.test_flows import Page
from tests.support import scalar


def test_draft_publish_remind_withdraw(app,browser,live):
    load_snapshot(app,"D1")
    browser.get(live)
    browser.delete_all_cookies()
    p=Page(browser,live)
    p.login("admin01")
    p.go("/admin/notices?activity_id=26&compose=1")
    p.find("#notice-compose [name=title]").send_keys("培训通知")
    p.find("#notice-compose [name=body]").send_keys("请提前到场。")
    p.find("#draft").click()
    p.find("[data-plan]").click()
    assert p.find("#notice-compose [name=title]").get_attribute("value")=="培训通知"
    p.wait.until(lambda _: p.find("#notice-compose .actions .s").is_enabled())
    p.find("#notice-compose .actions .s").click()
    p.find("#notice-preview .actions .s").click()
    p.find("[data-op=remind]").click()
    p.wait.until(lambda _: "18" in p.find("#notice-detail [role=alert]").text)
    p.find("[data-op=withdraw]").click()
    p.wait.until(ec.alert_is_present()).accept()
    p.wait.until(lambda _: scalar(app,"SELECT count(*) FROM notifications WHERE withdrawn_at IS NOT NULL")==2)
    p.go("/admin/notices")
    p.logout()
    p.login("stu02")
    p.go("/me/messages")
    assert "通知已撤回" in p.find("main").text
    assert "请提前到场" not in p.find("main").text
