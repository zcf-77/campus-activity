"""跨页面 V2.0 验收。每例独立快照，浏览器操作后由测试库交叉核对。"""
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as ec

from app.db import get_db
from tests.conftest import PASSWORD, set_clock
from tests.e2e.test_flows import Page
from tests.e2e.test_ui import scenario
from tests.support import scalar


@scenario("V201", "D1")
def test_profile_and_grants(case, scene, app):
    p = Page(*scene)
    p.login("stu01")
    p.find(".profile-entry").click()
    p.find('[data-open="contact"]').click()
    p.find('#contact [name="email"]').send_keys("student@example.org")
    p.find('#contact [name="current_password"]').send_keys(PASSWORD)
    p.find("#contact .s").click()
    p.contains("feedback", "已保存")
    assert scalar(app, "SELECT email FROM users WHERE account='stu01'") == "student@example.org"
    p.logout()
    p.login("admin01")
    assert not p.driver.find_elements(By.CSS_SELECTOR, '.sidebar a[href="/admin/students"]')
    with app.app_context(), get_db() as db:
        db.execute("""INSERT INTO admin_grants(admin_id,permission,granted_at)
                      VALUES(1,'student_manage','2026-12-26 10:00:00')""")
    p.driver.refresh()
    p.find('.sidebar a[href="/admin/students"]').click()
    p.find("#new-student").click()
    for name, value in {"student_no": "00041", "name": "陈同学", "college": "工学院",
                        "major": "软件工程", "class_name": "一班"}.items():
        p.find(f'dialog[open] [name="{name}"]').send_keys(value)
    p.find("dialog[open] .actions .s").click()
    p.wait.until(lambda d: scalar(app, "SELECT count(*) FROM users WHERE student_no='00041'") == 1)


@scenario("V202", "D0")
def test_automatic_schedule(case, scene):
    p = Page(*scene)
    p.login("admin01")
    p.new_activity()
    p.fill({"start_at": "2026-12-24T09:00", "end_at": "2026-12-24T09:20"})
    assert p.find("#reg_end").get_property("value") == "2026-12-24T09:00"
    assert p.find("#checkin_end").get_property("value") == "2026-12-24T09:20"
    assert "报名" in p.find("#adjustment").text
    p.find('[data-open="time-help"]').click()
    p.find("#time-help[open] [data-close]").click()


@scenario("V203", "D1")
def test_cancellation_to_student_history(case, scene, app):
    p = Page(*scene)
    p.login("admin01")
    p.go("/admin/activities/26")
    p.click("activities-stop")
    p.click("activities-stop-confirm")
    assert "原因" in p.find("#stop-error").text
    p.find("#stop-reason").send_keys("场地关闭")
    p.click("activities-stop-confirm")
    p.contains("activities-stop-confirm", "确认取消活动")
    assert "18" in p.find("#stop-warning").text
    assert scalar(app, "SELECT status FROM activities WHERE id=26") == "published"
    p.click("activities-stop-confirm")
    p.wait.until(ec.invisibility_of_element_located((By.ID, "stop-dialog")))
    assert scalar(app, "SELECT status FROM activities WHERE id=26") == "cancelled"
    p.logout()
    p.login("stu02")
    p.go("/me/registrations?status=cancelled")
    p.find(".mine td a").click()
    assert "场地关闭" in p.find(".participation").text
    assert not p.driver.find_elements(By.CSS_SELECTOR, "[data-register],[data-withdraw],[data-attend]")


@scenario("V204", "D1")
def test_rejoin_and_history(case, scene, app):
    p = Page(*scene)
    p.login("stu02")
    p.go("/me/registrations?status=upcoming")
    p.find("[data-withdraw]").click()
    p.find("#withdraw-dialog .actions [data-close]").click()
    assert scalar(app, "SELECT count(*) FROM registrations WHERE withdrawn_at IS NOT NULL") == 0
    p.find("[data-withdraw]").click()
    p.find("#confirm-withdraw").click()
    p.contains("feedback", "已取消报名")
    p.go("/me/registrations?status=cancelled")
    p.find(".mine td a").click()
    p.contains("registrations-remaining", "13 / 30")
    p.click("registrations-submit")
    p.contains("registrations-remaining", "12 / 30")
    assert scalar(app, "SELECT count(*) FROM registrations WHERE student_id=4 AND withdrawn_at IS NULL") == 1
    assert scalar(app, "SELECT count(*) FROM registrations WHERE student_id=4 AND withdrawn_at IS NOT NULL") == 1


@scenario("V205", "L")
def test_overlap_review(case, scene, app):
    p = Page(*scene)
    p.login("stu02")
    p.go("/activities/28")
    p.click("registrations-submit")
    assert "志愿服务培训" in p.find("#registration-conflict .hint").text
    p.find("#registration-conflict .actions [data-close]").click()
    assert scalar(app, "SELECT count(*) FROM registrations WHERE activity_id=28") == 0
    p.click("registrations-submit")
    p.find("#confirm-register").click()
    p.contains("registrations-state", "已报名")
    assert scalar(app, "SELECT count(*) FROM registrations WHERE activity_id=28") == 1


@scenario("V206", "D3")
def test_checkin_from_home(case, scene, app):
    p = Page(*scene)
    p.login("stu01")
    p.click("checkins-open")
    p.field("checkins-code").send_keys("021486", Keys.ENTER)
    p.contains("feedback", "签到成功")
    assert "已签到" in p.find(".agenda").text
    assert scalar(app, "SELECT count(*) FROM checkins") == 1
    assert not p.driver.find_elements(By.CSS_SELECTOR, "[data-attend]")


@scenario("V207", "D1")
def test_change_exit_after_deadline(case, scene, app):
    p = Page(*scene)
    set_clock(app, "26 13:00:00")
    p.login("admin01")
    p.go("/admin/activities/26/edit")
    p.fill({"location": "综合楼 305"})
    p.click("activities-publish")
    assert "18" in p.find("#review").text
    p.click("activities-confirm")
    p.field("activities-title")
    p.logout()
    p.login("stu02")
    p.go("/activities/26")
    p.find("[data-withdraw]").click()
    assert "无法重新报名" in p.find("#withdraw-dialog .hint").text
    p.find("#confirm-withdraw").click()
    p.contains("registrations-remaining", "13 / 30")
    assert not p.driver.find_elements(By.CSS_SELECTOR, "[data-register]")


@scenario("V208", "D1")
def test_notice_preview_and_read(case, scene, app):
    p = Page(*scene)
    p.login("admin01")
    p.go("/admin/notices?activity_id=26&compose=1")
    p.find("#notice-compose [name=title]").send_keys("出行安排")
    p.find("#notice-compose [name=body]").send_keys("请提前十分钟到场")
    p.find("#notice-compose .actions .s").click()
    assert "18" in p.find("#notice-preview b").text
    assert scalar(app, "SELECT count(*) FROM recipients") == 0
    p.find("#notice-preview .actions .s").click()
    p.find("#notice-detail[open]")
    assert scalar(app, "SELECT count(*) FROM recipients") == 18
    close = p.find("#notice-detail [data-close]")
    close.click()
    p.wait.until(ec.staleness_of(close))
    p.logout()
    p.login("stu02")
    p.find("#bell-toggle").click()
    p.find("#bell-items .unread")
    assert scalar(app, "SELECT count(*) FROM recipients WHERE read_at IS NOT NULL") == 0
    p.find("#bell-items .unread").click()
    assert "请提前十分钟" in p.find("#bell-content p").text
    p.wait.until(lambda d: scalar(app, "SELECT count(*) FROM recipients WHERE read_at IS NOT NULL") == 1)
    p.find("#bell-content a").click()
    p.field("activities-title")
    assert "出行安排" in p.find(".notice-link").text


@scenario("V209", "D3")
def test_projection_and_manual_checkin(case, scene, app):
    p = Page(*scene)
    p.login("admin01")
    p.go("/admin/attendance?activity_id=26&state=absent")
    p.click("checkins-display")
    p.find("[data-project]").click()
    projection = p.find("#display-dialog.projecting")
    assert "021486" in projection.text and "stu01" not in projection.text
    assert "测试学生" not in projection.text and "0 / 30" in projection.text
    p.find("[data-project]").click()
    p.wait.until(ec.invisibility_of_element_located((By.ID, "display-dialog")))
    p.click("checkins-manual")
    p.click("checkins-manual-confirm")
    assert "原因" in p.find("#manual-error").text
    p.find("#manual-reason").send_keys("现场核对签到表")
    p.click("checkins-manual-confirm")
    p.contains("feedback", "补签成功")
    assert scalar(app, "SELECT count(*) FROM checkins WHERE method='manual' AND operator_id=1") == 1
    p.logout()
    p.login("stu01")
    p.go("/activities/26")
    p.contains("registrations-state", "已签到")
    assert "管理员补签" in p.find(".participation").text


@scenario("V210", "D1")
def test_message_center_and_batch_receipt(case, scene, app):
    with app.app_context(), get_db() as db:
        for n in range(2):
            notice = db.execute("""INSERT INTO notifications(kind,title,body,scope,sent_at,event_key)
                                   VALUES('campus',?,?,'全校','2026-12-26 09:59:00',?)""",
                                (f"公告{n}", f"校园通知正文{n}", f"campus-{n}")).lastrowid
            db.execute("INSERT INTO recipients(notice_id,user_id) VALUES(?,3)", (notice,))
    p = Page(*scene)
    p.login("stu01")
    p.find(f'a[href="/me/messages?notice_id={notice}"]').click()
    assert "校园通知正文1" in p.find("#letter .body").text
    p.wait.until(lambda d: scalar(app, "SELECT count(*) FROM recipients WHERE read_at IS NOT NULL") == 1)
    p.find("#letter .actions [data-close]").click()
    p.go("/me/messages?unread=1")
    assert "公告0" in p.find("#messages").text and "公告1" not in p.find("#messages").text
    p.find("#mark-all").click()
    p.wait.until(lambda d: scalar(app, "SELECT count(*) FROM recipients WHERE read_at IS NULL") == 0)
    p.driver.refresh()
    assert "暂无未读消息" in p.find("#messages").text


@scenario("V211", "D5")
def test_settlement_from_work_queue(case, scene, app):
    p = Page(*scene)
    p.login("admin01")
    p.go("/admin/settlements?status=pending&from_date=2026-12-26&to_date=2026-12-26")
    p.click("points-preview")
    assert p.find("dialog[open] [data-value=total]").text == "56 分"
    p.click("points-confirm")
    p.click("points-receipt")
    assert "发放明细" in p.find("dialog[open]").text
    assert "2026-12-27 16:00:00" in p.find("#batch-origin").text
    assert not p.driver.find_element(By.CSS_SELECTOR, "[data-testid=points-confirm]").is_displayed()
    assert scalar(app, "SELECT count(*) FROM point_records") == 28
    assert scalar(app, "SELECT sum(amount) FROM point_records") == 56


@scenario("V212", "D6")
def test_points_range_and_back(case, scene):
    p = Page(*scene)
    p.login("stu01")
    query = "/me/points?from_date=2026-12-25&to_date=2026-12-25"
    p.go(query)
    assert p.field("points-total").text == "7"
    assert len(p.driver.find_elements(By.CSS_SELECTOR, ".ledger [data-activity-id]")) == 1
    p.find('.ledger [data-activity-id="25"] a').click()
    p.find(".back").click()
    p.wait.until(ec.url_to_be(p.origin + query))
    assert p.find('[name="to_date"]').get_property("value") == "2026-12-25"
