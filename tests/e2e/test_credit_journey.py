"""学生补签、负责人结算、差额复核与统计。"""
from selenium.webdriver.support import expected_conditions as ec

from tests.conftest import set_clock
from tests.e2e.test_flows import Page
from tests.e2e.test_ui import scenario
from tests.support import scalar


def request_ticket(p, kind):
    p.find(f'button[data-ticket="{kind}"]').click()
    p.find('#participation-request [name=reason]').send_keys("请复查现场记录")
    p.find("#participation-request .s").click()
    p.wait.until(ec.url_to_be(p.origin + "/me/tickets"))
    assert "请复查现场记录" in p.find("body").text


def approve(p, target=None, delta=None):
    p.go("/admin/reviews")
    if target is not None:
        p.find("form[data-ticket] [name=target]").send_keys(str(target))
    p.find("form[data-ticket] [name=comment]").send_keys("已核对现场记录")
    submit = p.find("form[data-ticket] [value=approve]")
    submit.click()
    if target is not None:
        alert = p.wait.until(ec.alert_is_present())
        assert f"变动 {delta} 分" in alert.text
        alert.accept()
    p.wait.until(ec.staleness_of(submit))
    assert "已核对现场记录" in p.find("body").text


@scenario("V3Credit", "D4")
def test_credit_journey(case, scene, app):
    p = Page(*scene)
    p.login("stu29")
    p.go("/me/registrations")
    request_ticket(p, "makeup")
    p.logout()
    set_clock(app, "27 16:00:00")
    p.login("admin01")
    p.go("/admin/settlements")
    p.find('a[href="/admin/reviews"]')
    assert "待审补签" in p.find("body").text
    approve(p)
    p.go("/admin/activities/26")
    p.settle(29, 58)
    p.logout()
    for expected, target, delta in [(2, 1, -1), (1, 2, 1)]:
        p.login("stu29")
        p.go("/me/points")
        assert p.field("points-total").text == str(expected)
        request_ticket(p, "appeal")
        p.logout()
        p.login("admin01")
        approve(p, target, delta)
        p.go("/admin/statistics?activity_id=26")
        p.find("details summary").click()
        assert "1 场活动" in p.find("details[open]").text
        assert "96.7%" in p.find("tbody").text
        assert p.find("tbody td:last-child").text == str(56 + target)
        p.logout()
    assert scalar(app, "SELECT count(*) FROM checkins") == 29
    assert scalar(app, "SELECT sum(amount) FROM point_records WHERE kind='original'") == 58
    assert scalar(app, "SELECT count(*) FROM point_records WHERE kind='adjustment'") == 2
