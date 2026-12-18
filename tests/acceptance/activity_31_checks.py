from tests.acceptance.viewport_checks import desktop
from tests.e2e.conftest import browser
from tests.integration.test_delivery_boundaries import publish
from tests.integration.test_notices_v2 import DATA
from tests.support import client


def test_activity_notice_drilldown(app, desktop):
    admin = client(app, "D1", "M1")
    nid = publish(admin, dict(DATA, scope="selected", students=["stu02"]))["id"]
    desktop.login("admin01")
    desktop.go("/admin/activities/26?tab=notices")
    desktop.find(f'a[href*="notice_id={nid}"]').click()
    assert DATA["body"] in desktop.find("#notice-detail[open]").text
    desktop.find("[data-op=correct]").click()
    assert "原接收人" in desktop.find("#correction").text
    desktop.wait.until(lambda d: "预计接收 1 人" in desktop.find("#target-count").text)
    desktop.find("#notice-compose .actions .s").click()
    assert "1 人" in desktop.find("#notice-preview[open] b").text
    assert desktop.driver.execute_script("return document.documentElement.scrollWidth<=innerWidth")


def test_review_plan_from_inbox(app, desktop):
    from app.notices.plans import scan
    from tests.conftest import set_clock
    from tests.support import payload, post, scalar
    from tests.integration.test_notices_v2 import ROOT
    from tests.acceptance.notice_checks import leave

    admin = client(app, "D1", "M1")
    target = dict(DATA, planned_at="2026-12-26T11:00")
    preview = payload(post(admin, ROOT+"/preview", target))
    pid = payload(post(admin, ROOT, dict(target, preview_token=preview["preview_token"])))["plan_id"]
    leave(app)
    set_clock(app, "26 11:00:00")
    with app.app_context():
        scan()
    mid = scalar(app, "SELECT id FROM notifications WHERE event_key LIKE 'review-plan:%'")
    desktop.login("admin01")
    desktop.go(f"/admin/messages?notice_id={mid}")
    desktop.find("#letter[open] a").click()
    desktop.find(f"#plan-{pid} [data-plan]").click()
    assert not desktop.find('#notice-compose [name="planned_at"]').get_attribute("value")
    desktop.wait.until(lambda d: "预计接收 17 人" in desktop.find("#target-count").text)


def test_settled_roster_amounts(app, desktop):
    from tests.integration.test_appeal_v3 import review, submit
    from tests.support import scalar

    student = client(app, "D6")
    admin = client(app, user="M1")
    original = scalar(app, "SELECT id FROM credit_ledger WHERE activity_id=26 AND student_id=3")
    review(admin, submit(student, 3, original), 2, 0)
    desktop.login("admin01")
    for url in ("/admin/activities/26?tab=roster", "/admin/attendance?activity_id=26"):
        desktop.go(url)
        assert "净额 54 分" in desktop.find("main").text
        assert "调整 -2" in desktop.find(".roster").text
        assert desktop.driver.execute_script("return document.documentElement.scrollWidth<=innerWidth")
