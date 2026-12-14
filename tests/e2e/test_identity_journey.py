import re

from selenium.webdriver.support import expected_conditions as ec

from tests.e2e.test_flows import Page
from tests.e2e.test_ui import scenario
from tests.support import scalar


@scenario("V301", "D0")
def test_self_service_credentials(case, scene, app):
    p = Page(*scene)
    account = "202609119"
    first, second, third = "Sample-login-01", "Sample-login-02", "Sample-login-03"

    def fill(**fields):
        for name, value in fields.items():
            p.find(f'[name="{name}"]').send_keys(value)

    p.go("/login")
    p.find('a[href="/register"]').click()
    fill(identifier=account, name="钟同学")
    p.find("#next").click()
    fill(college="法学院", major="法学", entry_year="2026", class_name="一班",
         mobile="13900011918", email="student119@example.org")
    p.find("#next").click()
    fill(password=first, confirm=first)
    p.find("#show").click()
    assert p.find('[name="password"]').get_attribute("type") == "text"
    p.find("#next").click()
    assert p.field("auth-account").get_property("value") == account
    p.field("auth-password").send_keys(first)
    p.click("auth-submit")
    p.find(".profile-entry").click()
    p.find('[data-open="change-password"]').click()
    for name, value in dict(current_password=first, new_password=second, confirm_password=second).items():
        p.find(f'#change-password [name="{name}"]').send_keys(value)
    p.find("#change-password .s").click()
    p.wait.until(ec.url_to_be(p.origin + "/login"))
    p.login(account, second)
    p.wait.until(ec.url_to_be(p.origin + "/home"))
    p.logout()

    p.find('a[href="/recover"]').click()
    fill(identifier=account)
    p.find("#send").click()
    p.find("#verification")
    p.find("#mail").click()
    code = p.wait.until(lambda d: re.search(r"[0-9]{6}", p.find("#info").text))
    fill(code=code.group())
    p.find("#verify").click()
    fill(new_password=third, confirm_password=third)
    p.find("#finish").click()
    p.wait.until(ec.url_to_be(p.origin + "/login"))
    p.login("student119@example.org", third)
    p.wait.until(ec.url_to_be(p.origin + "/home"))
    assert scalar(app, "SELECT count(*) FROM challenges WHERE consumed_at IS NOT NULL") == 1
