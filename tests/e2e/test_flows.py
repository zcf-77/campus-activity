"""第八阶段的 E01–E12。浏览器做业务操作，数据库仅用于事后核对。"""
import csv
from pathlib import Path

import pytest
from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import Select, WebDriverWait

from tests.conftest import PASSWORD, set_clock
from tests.e2e.conftest import edge
from tests.support import FORM, scalar


class Page:
    def __init__(self, driver, origin):
        self.driver = driver
        self.origin = origin
        self.wait = WebDriverWait(driver, 6, poll_frequency=.1,
                                  ignored_exceptions=(StaleElementReferenceException,))

    def go(self, path):
        self.driver.get(self.origin + path)

    def find(self, selector):
        return self.wait.until(ec.visibility_of_element_located((By.CSS_SELECTOR, selector)))

    def field(self, key):
        return self.find(f'[data-testid="{key}"]')

    def click(self, key):
        self.field(key).click()

    def contains(self, key, text):
        self.wait.until(ec.text_to_be_present_in_element(
            (By.CSS_SELECTOR, f'[data-testid="{key}"]'), text))

    def logout(self):
        self.click("auth-logout")
        self.wait.until(ec.url_to_be(self.origin + "/login"))
        self.field("auth-account")

    def login(self, account, password=PASSWORD):
        self.go("/login")
        self.field("auth-account").send_keys(account)
        self.field("auth-password").send_keys(password)
        document_start = self.driver.execute_script("return performance.timeOrigin")
        self.click("auth-submit")
        self.wait.until(lambda d: d.execute_script(
            "return performance.timeOrigin !== arguments[0] && document.readyState === 'complete'",
            document_start))
        if password == PASSWORD:
            path = "/admin" if account.startswith("admin") else "/home"
            self.wait.until(ec.url_to_be(self.origin + path))

    def new_activity(self):
        self.click("activities-new")
        self.click("activities-help")
        self.wait.until(ec.invisibility_of_element_located((By.ID, "time-help")))

    def fill(self, data):
        if "start_at" in data:
            data = {"category": "志愿服务", "organizer": "校青协", **data}
        for name, value in data.items():
            if name == "action":
                continue
            field = self.find(f'[name="{name}"]')
            if name == "reg_start" and not field.is_enabled():
                self.find("#instant").click()
            if field.tag_name == "select":
                Select(field).select_by_visible_text(value)
            elif field.get_attribute("type") == "datetime-local":
                self.driver.execute_script("""
                  arguments[0].value = arguments[1];
                  arguments[0].dispatchEvent(new Event('input', {bubbles:true}));
                """, field, value)
            else:
                field.clear()
                field.send_keys(value)

    def publish(self):
        self.click("activities-publish")
        self.click("activities-confirm")
        self.contains("activities-title", FORM["title"])
        return self.find("[data-activity-id]").get_attribute("data-activity-id")

    def attend(self, code):
        self.click("checkins-open")
        self.field("checkins-code").send_keys(code, Keys.ENTER)
        self.contains("registrations-state", "已签到")

    def settle(self, count, total):
        self.click("points-preview")
        assert self.find('dialog[open] [data-value=count]').text == f"{count} 人"
        assert self.find('dialog[open] [data-value=total]').text == f"{total} 分"
        self.click("points-confirm")
        self.contains("points-summary", "已结算")
        self.driver.refresh()
        self.contains("points-summary", f"共 {total} 分")
        assert not self.driver.find_elements(By.CSS_SELECTOR, '[data-testid="points-preview"]')
        self.click("points-receipt")
        assert self.find('dialog[open] [data-value=total]').text == f"{total} 分"
        assert not self.driver.find_element(By.CSS_SELECTOR, '[data-testid="points-confirm"]').is_displayed()
        self.find("dialog[open] .actions [data-close]").click()


def end_to_end(p, app):
    p.login("admin01")
    p.new_activity()
    p.fill(FORM)
    number = p.publish()
    second = edge()
    try:
        student = Page(second, p.origin)
        set_clock(app, "26 10:00:00")
        student.login("stu01")
        student.find(f'[data-activity-id="{number}"]').click()
        student.click("registrations-submit")
        student.contains("registrations-remaining", "29 / 30")
        set_clock(app, "26 14:08:00")
        p.login("admin01")
        p.go(f"/admin/activities/{number}")
        p.click("checkins-display")
        code = p.field("checkins-current").text.strip()
        assert len(code) == 6 and code.isdigit()
        student.driver.refresh()
        student.attend(code)
        set_clock(app, "27 16:00:00")
        p.login("admin01")
        p.go(f"/admin/activities/{number}")
        p.settle(1, 2)
        student.login("stu01")
        student.go("/me/points")
        assert student.field("points-total").text == "2"
        assert scalar(app, "SELECT count(*) FROM point_records") == 1
    finally:
        second.quit()


def auth(p, app):
    p.login("stu01", "wrong")
    p.contains("auth-error", "账号或密码错误")
    assert p.field("auth-password").get_attribute("value") == ""
    assert p.field("auth-account").get_attribute("value") == "stu01"
    p.login("stu01")
    p.logout()
    p.driver.back()
    p.wait.until(ec.url_to_be(p.origin + "/login"))
    p.login("admin01")


def filter_list(p, app):
    p.login("stu01")
    p.go("/activities")
    p.find('[href="/activities?status=open"]').click()
    assert [a.get_attribute("data-activity-id") for a in
            p.driver.find_elements(By.CSS_SELECTOR, ".event")] == ["26", "28"]
    p.find('[data-activity-id="26"]').click()
    p.contains("registrations-remaining", "12 / 30")
    p.find(".back").click()
    assert p.find('.filters [aria-current="true"]').text == "报名中"


def registration(p, app):
    p.login("stu01")
    p.go("/activities")
    p.find(".event").click()
    p.click("registrations-submit")
    p.contains("registrations-remaining", "11 / 30")
    p.driver.refresh()
    p.click("registrations-mine")
    assert len(p.driver.find_elements(By.CSS_SELECTOR, ".mine tbody tr")) == 1
    p.find(".mine td a").click()
    p.find(".back").click()
    assert p.driver.current_url.endswith("/me/registrations")


def correct_code(p, app):
    p.login("stu01")
    p.go("/me/registrations")
    p.find(".mine td:last-child a").click()
    p.click("checkins-open")
    field = p.field("checkins-code")
    field.send_keys("021485", Keys.ENTER)
    p.contains("checkins-error", "签到码错误")
    assert p.driver.switch_to.active_element == field
    field.clear()
    field.send_keys("021486", Keys.ENTER)
    p.contains("registrations-state", "已签到")
    p.driver.refresh()
    assert "14:08" in p.find(".participation").text
    assert scalar(app, "SELECT checked_at FROM checkins") == "2026-12-26 14:08:00"


def points(p, app):
    p.login("stu01")
    p.go("/me/points")
    assert p.field("points-total").text == "7"
    p.find('.ledger [data-activity-id="26"] a').click()
    p.find(".back").click()
    assert p.driver.current_url.endswith("/me/points")
    for account in ["stu29", "stu32"]:
        p.logout()
        p.login(account)
        p.go("/me/registrations")
        assert ("未获得" if account == "stu29" else "暂无报名记录") in p.find("main").text
        p.go("/me/points")
        assert p.field("points-total").text == "0"


def draft(p, app):
    p.login("admin01")
    p.new_activity()
    p.fill({"title": FORM["title"]})
    p.click("activities-save")
    number = p.find("[data-activity-id]").get_attribute("data-activity-id")
    p.click("activities-edit")
    assert p.find("[name=title]").get_attribute("value") == FORM["title"]
    p.fill(FORM)
    p.click("activities-publish")
    p.find("dialog[open] [data-close]").click()
    assert scalar(app, "SELECT status FROM activities") == "draft"
    assert p.publish() == number
    p.logout()
    p.login("stu01")
    p.go("/activities")
    assert p.find(".event h2").text == FORM["title"]


def validation(p, app):
    p.login("admin01")
    p.new_activity()
    p.click("activities-publish")
    p.wait.until(lambda d: d.switch_to.active_element.get_attribute("name") == "title")
    p.fill({**FORM, "capacity": "0"})
    p.click("activities-publish")
    assert p.find("#capacity-error").text
    p.fill({"capacity": "30", "checkin_end": "2026-12-26T16:01"})
    p.click("activities-publish")
    assert "截止" in p.find("#checkin_end-error").text
    p.fill({"checkin_end": FORM["checkin_end"]})
    p.publish()
    assert scalar(app, "SELECT count(*) FROM activities") == 1


def roster(p, app):
    # 28 人已签到，截止前检查展示码，截止时复核入口关闭。
    set_clock(app, "26 14:29:59")
    p.login("admin01")
    p.go("/admin/activities/26?tab=roster")
    for count in [20, 10]:
        assert len(p.driver.find_elements(By.CSS_SELECTOR, ".roster tbody tr")) == count
        assert "30 / 30" in p.find(".summary").text and "28" in p.find(".summary").text
        if count == 20:
            p.click("activities-next")
    p.click("checkins-display")
    assert p.field("checkins-current").text == "021486"
    p.driver.switch_to.active_element.send_keys(Keys.ESCAPE)
    p.wait.until(lambda d: d.switch_to.active_element == p.field("checkins-display"))
    set_clock(app, "26 14:30:00")
    p.driver.refresh()
    assert not p.driver.find_elements(By.CSS_SELECTOR, "[data-display]")


def settle(p, app):
    p.login("admin01")
    p.go("/admin/activities/26")
    p.click("points-preview")
    p.find("dialog[open] [data-close]").click()
    assert not scalar(app, "SELECT count(*) FROM point_records")
    p.settle(28, 56)
    p.logout()
    p.login("stu01")
    p.go("/me/points")
    assert p.field("points-total").text == "2"


def empty(p, app):
    p.login("admin01")
    p.go("/admin/activities/27")
    p.settle(0, 0)
    assert scalar(app, "SELECT settled_at FROM activities") == "2026-12-27 16:00:00"


def expired(p, app):
    p.login("stu01")
    p.go("/activities/26")
    original = p.driver.current_window_handle
    p.driver.switch_to.new_window("tab")
    p.go("/activities")
    p.logout()
    p.driver.close()
    p.driver.switch_to.window(original)
    p.click("registrations-submit")
    p.contains("feedback", "登录已失效")
    p.login("stu01")
    p.go("/activities/26")
    p.contains("registrations-remaining", "12 / 30")
    assert scalar(app, "SELECT count(*) FROM registrations") == 18


SCENARIOS = dict(zip((f"E{i:02}" for i in range(1, 13)), (
    end_to_end, auth, filter_list, registration, correct_code, points,
    draft, validation, roster, settle, empty, expired), strict=True))
with (Path(__file__).parents[1] / "data/cases.csv").open(encoding="utf-8", newline="") as source:
    CASES = list(csv.DictReader(source))
assert [case["case_id"] for case in CASES] == list(SCENARIOS)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["case_id"])
def test_scenario(app, case, scene):
    SCENARIOS[case["case_id"]](Page(*scene), app)
