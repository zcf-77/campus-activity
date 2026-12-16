from selenium.webdriver.support.ui import Select
from tests.conftest import app,load_snapshot,set_clock
from tests.e2e.conftest import browser
from tests.acceptance.account_checks import add_grant
from tests.support import client, payload, post, scalar
from app.db import get_db
from PIL import Image
import pytest
import threading
from werkzeug.serving import make_server
from tests.e2e.test_flows import Page


@pytest.fixture
def live(app,browser):
    server=make_server("127.0.0.1",0,app,threaded=True)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    origin=f"http://127.0.0.1:{server.server_port}"
    try:
        browser.get(origin+"/login")
        browser.delete_all_cookies()
        browser.execute_script("sessionStorage.clear();localStorage.clear()")
        yield origin
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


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
    fill("major","法学")
    fill("entry_year","2025")
    fill("class_name","一班")
    fill("mobile","13900000002")
    fill("email","student@example.org")
    p.find("#next").click()
    fill("password","River!Beacon76")
    fill("confirm","River!Beacon76")
    p.find("#next").click()
    assert p.field("auth-account").get_property("value")=="demo072"
    assert scalar(app,"SELECT department FROM users WHERE account='demo072'") is None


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


def test_q010(app,live,browser):
    load_snapshot(app,"D0")
    p=Page(browser,live)
    p.go("/login")
    account=p.field("auth-account")
    account.send_keys("stu02")
    p.find("#clear-account").click()
    assert account==browser.switch_to.active_element and not account.get_property("value")
    account.send_keys("stu01")
    secret=p.field("auth-password")
    secret.send_keys("Wrong")
    browser.execute_script("arguments[0].dispatchEvent(new KeyboardEvent('keyup',{modifierCapsLock:true,bubbles:true}))",secret)
    assert "大写" in p.find("#caps").text
    for kind in ("text","password"):
        p.field("auth-reveal").click()
        assert secret.get_property("type")==kind and secret.get_property("value")=="Wrong"
    p.click("auth-submit")
    p.contains("auth-error","错误")
    assert not scalar(app,"SELECT count(*) FROM sessions")
    p.field("auth-password").send_keys("Test519!")
    p.click("auth-submit")
    p.wait.until(lambda d:d.current_url==live+"/home")


def test_q018(app,live,browser,tmp_path):
    load_snapshot(app,"D0")
    p=Page(browser,live)
    p.login("stu01")
    p.go("/me/profile")
    good=tmp_path/"crop.png"
    img=Image.new("RGB",(600,480),"blue")
    img.paste("green",(300,0,600,480))
    img.save(good)
    def open_image(path):
        p.find("button.portrait").click()
        p.find("#avatar input[type=file]").send_keys(str(path))
    def crop():
        open_image(good)
        p.find("#crop canvas")
        browser.execute_script("""document.querySelectorAll('#crop input').forEach((el,i)=>{
            el.value=[100,100,0][i];el.dispatchEvent(new Event('input',{bubbles:true}));
        })""")
        assert browser.execute_script("return document.querySelector('#crop canvas').getContext('2d').getImageData(0,0,1,1).data[1]")==128
    crop()
    p.find("#avatar [data-close]").click()
    assert not scalar(app,"SELECT avatar_key FROM users WHERE id=3")
    crop()
    p.find("#avatar .s").click()
    nav=p.find(".profile-entry img")
    portrait=p.find("button.portrait img")
    assert nav.get_property("src")==portrait.get_property("src")
    saved=scalar(app,"SELECT avatar_key FROM users WHERE id=3")
    with Image.open(app.config["MEDIA_ROOT"]/saved) as uploaded:
        assert uploaded.getpixel((160,160))[1]>120
    for data in [b"bad",good.read_bytes()+bytes(5000000)]:
        bad=tmp_path/"bad.png"
        bad.write_bytes(data)
        open_image(bad)
        p.wait.until(lambda d:"5 MB" in p.find("#avatar [role=alert]").text)
        p.find("#avatar [data-close]").click()
        assert scalar(app,"SELECT avatar_key FROM users WHERE id=3")==saved
    p.find("button.portrait").click()
    p.find("#remove-avatar").click()
    p.find(".profile-entry span.avatar")
    assert not scalar(app,"SELECT avatar_key FROM users WHERE id=3")


def test_q024_picker(app,live,browser):
    m=client(app,"D0","M1")
    add_grant(app,"system")
    p=Page(browser,live)
    p.go("/register")
    parent=None
    for kind,label in (("college","甲院"),("major","甲专业"),("grade","2025"),("class","一班")):
        parent=payload(post(m,"/api/admin/units",dict(kind=kind,name=label,parent_id=parent)))["id"]
    browser.refresh()
    p.find('[name=identifier]').send_keys("demo724")
    p.find('[name=name]').send_keys("学生")
    p.find("#next").click()
    def options(key):
        return browser.execute_script("return Array.from(document.getElementById(arguments[0]).options,o=>o.value)",key)
    for key,field,label in (("colleges","college","甲院"),("majors","major","甲专业"),
                            ("grades","entry_year","2025"),("classes","class_name","一班")):
        assert label in options(key)
        p.find(f"[name={field}]").send_keys(label)
    p.find("[name=college]").clear()
    p.find("[name=college]").send_keys("法学院")
    assert "甲专业" not in options("majors") and not options("grades") and not options("classes")


def test_q036_browser(app,live,browser):
    load_snapshot(app,"D0")
    p=Page(browser,live)
    p.go("/login")
    p.field("auth-account").send_keys("stu01")
    def submit():
        start = browser.execute_script("return performance.timeOrigin")
        p.click("auth-submit")
        p.wait.until(lambda d:d.execute_script(
            "return performance.timeOrigin !== arguments[0] && document.readyState === 'complete'", start))

    for second in (0,7,21,39,55):
        set_clock(app,f"24 08:00:{second:02d}")
        p.field("auth-password").send_keys("wrong")
        submit()
        if second<55:
            p.contains("auth-error","错误")
    p.contains("auth-error","2026-12-24 08:15:55")
    assert "剩余" in p.find("#retry").text
    assert scalar(app,"SELECT count(*) FROM login_events WHERE result='failed'")==5
    set_clock(app,"24 08:15:54")
    p.field("auth-password").send_keys("Test519!")
    submit()
    p.contains("auth-error","2026-12-24 08:15:55")
    assert not scalar(app,"SELECT count(*) FROM sessions")
    set_clock(app,"24 08:15:55")
    p.field("auth-password").send_keys("Test519!")
    submit()
    p.wait.until(lambda d:d.current_url==live+"/home")


def test_q005_focus(app,live,browser):
    load_snapshot(app,"D0")
    p=Page(browser,live)
    def fill(name,value):
        field=p.find(f"#register [name={name}]")
        field.clear()
        if value:
            field.send_keys(value)
    def invalid(name):
        p.find("#next").click()
        p.wait.until(lambda d: d.switch_to.active_element.get_attribute("name")==name)
        assert browser.switch_to.active_element.get_attribute("validationMessage")
    for role in ("admin","student"):
        p.go("/register")
        Select(p.find("[name=identity]")).select_by_value(role)
        fill("name","测试")
        invalid("identifier")
        fill("identifier","A0968")
        fill("name","")
        invalid("name")
    fill("name","测试")
    p.find("#next").click()
    for name,value in (("college","甲院"),("major","甲专业"),("entry_year","2025"),("class_name","一班")):
        fill(name,value)
    fill("email","sample@example.org")
    for value in ("","123"):
        fill("mobile",value)
        invalid("mobile")
    fill("mobile","13900000001")
    for value in ("","abc"):
        fill("email",value)
        invalid("email")
    assert scalar(app,"SELECT count(*) FROM users")==34
