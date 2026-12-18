"""交互回归。共用第八阶段的数据库快照、Edge 会话和测试时钟。"""
import pytest
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as ec

from app.db import get_db
from tests.conftest import set_clock
from tests.e2e.test_flows import Page
from tests.support import FORM, scalar


def scenario(number, snapshot):
    case = {"case_id": number, "precondition": snapshot}
    return pytest.mark.parametrize("case", [case], ids=[number])


def before_checkin(scene, app, time):
    p = Page(*scene)
    set_clock(app, "26 " + time)
    p.login("stu01")
    p.go("/activities/26")
    p.contains("registrations-state", "已报名")
    assert not p.driver.find_elements(By.CSS_SELECTOR, '[data-testid="checkins-open"]')
    return p


@scenario("UI01", "D3")
def test_checkin_opens_at_start(case, scene, app):
    p = before_checkin(scene, app, "13:59:59")
    set_clock(app, "26 14:00:00")
    p.contains("registrations-state", "签到中")
    p.click("checkins-open")
    assert p.field("checkins-code").is_enabled()


@scenario("UI02", "D3")
def test_recheck_on_tab_return(case, scene, app):
    p = before_checkin(scene, app, "13:50:00")
    original = p.driver.current_window_handle
    p.driver.switch_to.new_window("tab")
    set_clock(app, "26 14:08:00")
    p.driver.switch_to.window(original)
    p.wait.until(lambda d: d.execute_script("return !document.hidden"))
    p.contains("registrations-state", "签到中")
    assert p.field("checkins-open").is_enabled()


@scenario("UI03", "D3")
def test_checkin_error_clears_on_edit_and_reopen(case, scene, app):
    p = Page(*scene)
    p.login("stu01")
    p.go("/activities/26")
    p.click("checkins-open")
    code = p.field("checkins-code")
    code.send_keys("021485", Keys.ENTER)
    p.contains("checkins-error", "签到码错误")
    assert code.get_attribute("aria-invalid") == "true"
    code.send_keys(Keys.CONTROL, "a", Keys.NULL, "021484")
    error = p.driver.find_element(By.CSS_SELECTOR, '[data-testid="checkins-error"]')
    assert not error.get_property("textContent").strip()
    assert code.get_attribute("aria-invalid") != "true"
    code.send_keys(Keys.ENTER)
    p.contains("checkins-error", "签到码错误")
    p.find("dialog[open] .actions [data-close]").click()
    p.wait.until(ec.invisibility_of_element(code))
    p.click("checkins-open")
    reopened = p.field("checkins-code")
    assert reopened.get_property("value") == ""
    assert reopened.get_attribute("aria-invalid") != "true"
    assert not error.get_property("textContent").strip()
    assert scalar(app, "SELECT count(*) FROM checkins") == 0


@scenario("UI04", "D0")
def test_enter_never_submits_activity_form(case, scene, app):
    p = Page(*scene)
    p.login("admin01")
    p.new_activity()
    title = FORM["title"]
    p.find("[name=title]").send_keys(title, Keys.ENTER)
    assert p.driver.current_url.endswith("/admin/activities/new")
    assert p.find("[name=title]").get_property("value") == title
    assert not p.driver.find_elements(By.CSS_SELECTOR, "dialog[open]")
    assert scalar(app, "SELECT count(*) FROM activities") == 0
    p.click("activities-save")
    p.click("activities-edit")
    edit_url = p.driver.current_url
    p.find("[name=location]").send_keys(FORM["location"], Keys.ENTER)
    assert p.driver.current_url == edit_url
    assert p.find("[name=location]").get_property("value") == FORM["location"]
    assert not p.driver.find_elements(By.CSS_SELECTOR, "dialog[open]")
    assert scalar(app, "SELECT count(*) FROM activities WHERE status='draft' AND location IS NULL") == 1


@scenario("UI05", "D5")
def test_settlement_locked_until_response(case, scene, app):
    p = Page(*scene)
    p.login("admin01")
    p.go("/admin/activities/26")
    p.click("points-preview")
    assert p.find("dialog[open] [data-value=total]").text == "56 分"
    # 只延迟真实确认请求的响应交付，预览与数据库事务均正常执行。
    p.driver.execute_script("""
        const originalFetch = window.fetch.bind(window);
        const gate = new Promise(resolve => { window.releaseSettlement = resolve; });
        window.settlementRequests = 0;
        window.fetch = async (url, init) => {
            const response = await originalFetch(url, init);
            if (init?.method === "POST" && response.url.endsWith("/settlement")) {
                window.settlementRequests++;
                await gate;
            }
            return response;
        };
    """)
    try:
        p.click("points-confirm")
        p.wait.until(lambda d: d.execute_script("return window.settlementRequests > 0"))
        assert not p.field("points-confirm").is_enabled()
        controls = p.driver.find_elements(By.CSS_SELECTOR, "dialog[open] [data-close]")
        assert len(controls) == 2
        assert all(not c.is_enabled() and not c.is_displayed() for c in controls)
        p.driver.execute_script("arguments[0].click()", p.field("points-confirm"))
        ActionChains(p.driver).send_keys(Keys.ENTER).perform()
        ActionChains(p.driver).send_keys(Keys.ESCAPE).perform()
        assert p.driver.execute_async_script("""
            const done = arguments[0];
            requestAnimationFrame(() => requestAnimationFrame(() =>
                done(document.getElementById("settlement-dialog").open)));
        """)
        assert p.driver.execute_script("return window.settlementRequests") == 1
    finally:
        p.driver.execute_script("window.releaseSettlement?.()")
    p.contains("points-summary", "已结算")
    assert scalar(app, "SELECT count(*) FROM point_records") == 28
    assert scalar(app, "SELECT sum(amount) FROM point_records") == 56


@scenario("UI06", "L")
def test_admin_filter_survives_detail(case, scene):
    p = Page(*scene)
    p.login("admin01")
    p.go("/admin/activities")
    p.find('.filters a[href*="status=published"]').click()
    p.find('[data-activity-id="26"] a').click()
    p.contains("activities-title", FORM["title"])
    p.find(".back").click()
    assert p.find('.filters [aria-current="true"]').text == "已发布"
    ids = [row.get_attribute("data-activity-id") for row in
           p.driver.find_elements(By.CSS_SELECTOR, ".admin-table [data-activity-id]")]
    assert sorted(ids) == ["25", "26", "27"]


@pytest.fixture
def desktop(scene):
    p = Page(*scene)
    override = "Emulation.setDeviceMetricsOverride"
    p.driver.execute_cdp_cmd(override, dict(width=1366, height=768, deviceScaleFactor=1, mobile=False))
    try:
        p.login("stu01")
        yield p
    finally:
        p.driver.execute_cdp_cmd(override, dict(width=1440, height=900, deviceScaleFactor=1, mobile=False))


@scenario("UI07", "D6")
def test_desktop_personal_lists(case, desktop):
    p = desktop
    for path, selector in [("/me/registrations", ".mine"), ("/me/points", ".ledger")]:
        p.go(path)
        table = p.find(selector)
        assert FORM["title"] in table.text
        assert p.driver.execute_script("""
            if (innerWidth !== 1366 || document.documentElement.scrollWidth > 1366) return false;
            for (let el = arguments[0]; el; el = el.parentElement) {
                if (el.clientWidth && el.scrollWidth > el.clientWidth + 1) return false;
            }
            return true;
        """, table), path


@scenario("UI08", "D3")
def test_desktop_checkin_visible_without_scroll(case, desktop):
    p = desktop
    p.go("/activities/26")
    button = p.field("checkins-open")
    assert p.driver.execute_script("""
        const box = arguments[0].getBoundingClientRect();
        return scrollY === 0 && box.top >= 0 && box.bottom <= 768
            && box.left >= 0 && box.right <= 1366
            && arguments[0].contains(document.elementFromPoint(
                box.x + box.width / 2, box.y + box.height / 2));
    """, button)
    button.click()
    assert p.field("checkins-code").is_enabled()


@scenario("UI09", "D5")
def test_lost_settlement_response_reconciles(case, scene, app):
    p = Page(*scene)
    p.login("admin01")
    p.go("/admin/activities/26?tab=roster")
    p.click("activities-next")
    p.click("points-preview")
    p.field("points-confirm")
    p.driver.execute_script("""
        const original = window.fetch.bind(window);
        window.fetch = async (url, options) => {
            const response = await original(url, options);
            if (options?.method === 'POST') throw new TypeError('connection lost');
            return response;
        };
    """)
    p.click("points-confirm")
    p.contains("points-summary", "已结算")
    assert len(p.driver.find_elements(By.CSS_SELECTOR, ".roster tbody tr")) == 10
    assert scalar(app, "SELECT count(*) FROM point_records") == 28
    assert scalar(app, "SELECT sum(amount) FROM point_records") == 56


@scenario("UI10", "D5")
def test_settlement_timeout_requires_recheck(case, scene, app):
    p = Page(*scene)
    p.login("admin01")
    p.go("/admin/activities/26")
    p.click("points-preview")
    p.field("points-confirm")
    p.driver.execute_script("""
        const original = window.fetch.bind(window);
        window.posts = 0;
        window.fetch = (url, options) => {
            if (options?.method === "POST") window.posts++;
            return new Promise((resolve, reject) =>
                options.signal.addEventListener("abort", () => reject(options.signal.reason)));
        };
        window.restore = () => { window.fetch = original; AbortSignal.timeout = timeout; };
        const timeout = AbortSignal.timeout.bind(AbortSignal);
        AbortSignal.timeout = ms => timeout(Math.min(ms, 120));
    """)
    p.click("points-confirm")
    p.contains("points-preview", "重新查询")
    p.driver.execute_script("window.restore()")
    p.click("points-preview")
    assert p.field("points-confirm").is_enabled()
    assert p.driver.execute_script("return window.posts") == 1
    assert scalar(app, "SELECT count(*) FROM point_records") == 0


@scenario("UI11", "D1")
def test_desktop_long_content_and_registration_deadline(case, desktop, app):
    p = desktop
    with app.app_context(), get_db() as db:
        db.execute("UPDATE activities SET title=?, description=? WHERE id=26",
                   ("校园志愿者" * 20, "活动说明" * 500))
    set_clock(app, "26 11:59:58")
    p.go("/activities/26")
    button = p.field("registrations-submit")
    assert p.driver.execute_script("""
        const rect = arguments[0].getBoundingClientRect();
        return rect.bottom <= innerHeight && rect.top >= 0 && document.documentElement.scrollWidth <= 1366;
    """, button)
    set_clock(app, "26 12:00:00")
    p.wait.until(ec.staleness_of(button))
    p.field("activities-title")
    assert not p.driver.find_elements(By.CSS_SELECTOR, "[data-register]")


@scenario("UI12", "D4")
def test_admin_code_cutoff_and_settlement_open(case, scene, app):
    p = Page(*scene)
    p.login("admin01")
    set_clock(app, "26 14:29:58")
    p.go("/admin/activities/26")
    p.click("checkins-display")
    code = p.field("checkins-current")
    set_clock(app, "26 14:30:00")
    p.wait.until(ec.staleness_of(code))
    p.field("activities-title")
    assert not p.driver.find_elements(By.CSS_SELECTOR, "[data-display]")
    set_clock(app, "26 15:59:59")
    p.driver.refresh()
    assert not p.driver.find_elements(By.CSS_SELECTOR, "[data-preview]")
    set_clock(app, "27 15:59:59")
    p.login("admin01")
    p.go("/admin/activities/26")
    assert not p.driver.find_elements(By.CSS_SELECTOR, "[data-preview]")
    set_clock(app, "27 16:00:00")
    assert p.field("points-preview").is_enabled()
