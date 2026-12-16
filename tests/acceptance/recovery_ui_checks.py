from tests.acceptance.identity_checks import live,browser
from tests.acceptance.account_checks import add_grant
from tests.conftest import app
from tests.e2e.test_flows import Page
from tests.integration.test_account_boundaries import accounts
from tests.support import payload, post, scalar


def test_manual_buttons(app,live,browser):
    admin=accounts(app)
    add_grant(app,"system")
    p=Page(browser,live)
    p.go("/recover")
    p.find("[name=identifier]").send_keys("stu01")
    p.find("#manual summary").click()
    p.find("[name=reason]").send_keys("无法接收邮件")
    p.find("#apply").click()
    p.find("#withdraw")
    assert not browser.find_element("id","supplement").is_displayed()
    tid=scalar(app,"SELECT id FROM tickets")
    payload(post(admin,f"/api/admin/reviews/{tid}/decision",dict(action="supplement",comment="请补充",version=1)))
    p.find("#query").click()
    p.find("#supplement")
    p.find("[name=reason]").send_keys("补充")
    p.find("#supplement").click()
    p.wait.until(lambda d:not d.find_element("id","supplement").is_displayed())
    p.find("#withdraw").click()
    p.wait.until(lambda d:"已撤回" in p.find("#info").text)
    assert not browser.find_element("id","withdraw").is_displayed()


def test_first_password(app,live,browser):
    c=accounts(app)
    tmp=payload(post(c,"/api/admin/students/3/reset-password",dict(version=1)))
    p=Page(browser,live)
    p.login("stu01",tmp["temporary_password"])
    value="Frost9!s"
    p.find("#first-password [name=new_password]").send_keys(value)
    p.find("#first-password [name=confirm_password]").send_keys(value)
    p.find("[data-show-password]").click()
    assert p.find("[name=new_password]").get_attribute("type")=="text"
    p.find("#first-password .s").click()
    p.field("auth-account")
    p.login("stu01",value)
    p.wait.until(lambda d:d.current_url==live+"/home")
