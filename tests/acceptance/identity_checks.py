from selenium.webdriver.support.ui import Select
from tests.conftest import app,load_snapshot
from tests.e2e.conftest import live,browser
from tests.e2e.test_flows import Page


def test_q003(app,live,browser):
    load_snapshot(app,"D0")
    p=Page(browser,live)
    p.go("/register")
    p.find('[name=identifier]').send_keys('demo072')
    p.find('[name=name]').send_keys('演示账号')
    p.find('#next').click()
    def fill(name,value):
        f=p.find(f'[name={name}]')
        f.clear()
        f.send_keys(value)
    fill("college","计算机与信息工程学院")
    fill("major","软件工程")
    fill("entry_year","2025")
    fill("class_name","一班")
    fill("entry_year","2026")
    assert not p.find('[name=class_name]').get_attribute("value")
    fill("college","法学院")
    assert not p.find('[name=major]').get_attribute("value")
    p.find("#previous").click()
    Select(p.find('[name=identity]')).select_by_value('admin')
    p.find('#next').click()
    assert p.find('[name=department]').is_enabled()
    assert not browser.find_element('name','college').is_enabled()
    p.find("#previous").click()
    Select(p.find('[name=identity]')).select_by_value('student')
    p.find('#next').click()
    assert not browser.find_element('name','department').is_enabled()
    assert p.find('[name=college]').is_enabled()


def test_q011(app,live,browser):
    load_snapshot(app,"D0")
    p=Page(browser,live)
    p.go("/login")
    p.find("#remember").click()
    p.field("auth-account").send_keys("stu01")
    p.field("auth-password").send_keys("Test519!")
    p.click("auth-submit")
    p.logout()
    p.go("/login")
    assert p.field("auth-account").get_attribute("value")=="stu01"
    assert not p.field("auth-password").get_attribute("value")
    p.find("#remember").click()
    p.field("auth-password").send_keys("Test519!")
    p.click("auth-submit")
    p.logout()
    p.go("/login")
    assert not p.field("auth-account").get_attribute("value")
