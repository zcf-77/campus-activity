"""V3 活动及参与操作。使用随机端口的真实服务和临时数据库。"""
from time import monotonic, sleep

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as ec

from app.db import get_db, transaction
from tests.conftest import load_snapshot, set_clock, PASSWORD
from tests.e2e.conftest import browser
from tests.acceptance.viewport_checks import desktop
from tests.acceptance import viewport_checks as original
from tests.integration.test_notices_v2 import send, DATA, ROOT
from tests.support import FORM, client, scalar, payload


def test_Q186(app, desktop):
    p = desktop
    m = client(app, "D1", "M1")
    p.login("stu02")
    d = p.driver
    count = (By.CSS_SELECTOR, "#bell-toggle span")
    p.wait.until(ec.text_to_be_present_in_element_attribute(count, "textContent", "0"))

    def dispatch(title):
        data = dict(DATA, title=title)
        preview = payload(send(m, data, ROOT+"/preview"))
        payload(send(m, dict(data, preview_token=preview["preview_token"])), 201)

    start = monotonic()
    dispatch("自行车停放")
    WebDriverWait(d, 75).until(ec.text_to_be_present_in_element(count, "1"))
    assert 55 <= monotonic() - start <= 75
    first = d.current_window_handle
    d.switch_to.new_window("tab")
    dispatch("请带好水杯")
    d.close()
    d.switch_to.window(first)
    p.wait.until(ec.text_to_be_present_in_element(count, "2"))
    p.find("#bell-toggle").click()
    p.find("#bell-items button").click()
    p.find("#bell-content a").click()
    assert "/activities/26" in d.current_url


def test_Q196(app, desktop):
    original.test_Q196(app, desktop)
    p = desktop
    p.driver.delete_all_cookies()
    p.login("admin01")
    p.go("/admin/reviews")
    claim = p.find("form[data-ticket] [value=claim]")
    claim.send_keys(Keys.ENTER)
    p.wait.until(ec.staleness_of(claim))
    p.find("form[data-ticket] [name=comment]").send_keys("请补充到场时间")
    p.find("form[data-ticket] [value=supplement]").send_keys(Keys.ENTER)
    p.wait.until(lambda _: scalar(app, "SELECT state FROM tickets") == "supplement")
    p.driver.delete_all_cookies()
    p.login("stu28")
    p.go("/me/tickets")
    assert "请补充到场时间" in p.find("main").text
    p.find("form[data-ticket] [name=reason]").send_keys("十四点零五分到场")
    p.find("form[data-ticket] [value=supplement]").send_keys(Keys.ENTER)
    p.wait.until(lambda _: scalar(app, "SELECT state FROM tickets") == "pending")


def test_Q041(app, desktop):
    p = desktop
    load_snapshot(app,"D0")
    p.login("admin01")
    path="/admin/activities/new"
    p.go(path)
    p.find("#time-help[open] #skip-help").click()
    p.click("activities-help")
    p.wait.until(ec.invisibility_of_element_located((By.ID,"time-help")))
    p.go(path)
    assert not p.driver.find_elements(By.CSS_SELECTOR,"#time-help[open]")
    p.find("[data-open=time-help]").click()
    p.find("#time-help[open] #skip-help").click()
    p.click("activities-help")
    p.wait.until(ec.invisibility_of_element_located((By.ID,"time-help")))
    p.go(path)
    assert not p.find("#time-help[open] #skip-help").is_selected()
    p.driver.delete_all_cookies()
    p.login("admin02")
    p.go(path)
    assert not p.find("#time-help[open] #skip-help").is_selected()


def new_activity(app,p):
    load_snapshot(app,"D0")
    p.login("admin01")
    p.go("/admin/activities/new")
    p.click("activities-help")
    p.wait.until(ec.invisibility_of_element_located((By.ID,"time-help")))


def test_Q043(app, desktop):
    p = desktop
    new_activity(app,p)
    p.fill({k:FORM[k] for k in ("title","description","location","capacity","points","start_at","end_at")})
    assert p.find("#instant").is_selected()
    assert p.find("#reg_end").get_property("value")=="2026-12-26T12:00"
    assert p.find("#checkin_end").get_property("value")=="2026-12-26T14:30"
    p.publish()
    assert scalar(app,"SELECT COUNT(*) FROM activities WHERE reg_start=published_at AND reg_end='2026-12-26 12:00:00' AND checkin_end='2026-12-26 14:30:00'")==1


def test_Q044(app,desktop):
    new_activity(app,desktop)
    desktop.fill({"start_at":"2026-12-24T09:00","end_at":"2026-12-24T09:20"})
    assert desktop.find("#reg_end").get_property("value")=="2026-12-24T09:00"
    assert desktop.find("#checkin_end").get_property("value")=="2026-12-24T09:20"
    assert "报名" in desktop.find("#adjustment").text


def test_Q045(app,desktop):
    p=desktop
    new_activity(app,p)
    p.fill(dict(FORM,start_at="2026-12-26T23:50",end_at="2026-12-27T00:20",
                checkin_start="2026-12-26T23:50",checkin_end="2026-12-27T00:25"))
    p.click("activities-publish")
    p.wait.until(lambda _: p.find("#checkin_end-error").text)
    assert p.find("#checkin_end").get_property("value")=="2026-12-27T00:25"
    assert scalar(app,"SELECT count(*) FROM activities WHERE status='published'")==0
    p.fill(dict(end_at="2026-12-27T00:30"))
    p.click("activities-publish")
    text=p.find("#review").text
    assert "2026-12-26 23:50" in text and "2026-12-27 00:30" in text
    p.click("activities-confirm")
    p.contains("activities-title",FORM["title"])


def test_Q047(app,desktop):
    p=desktop
    new_activity(app,p)
    p.driver.execute_cdp_cmd("Emulation.setTimezoneOverride",{"timezoneId":"UTC"})
    try:
        p.fill(FORM)
        aid=p.publish()
        p.driver.delete_all_cookies()
        p.login("stu01")
        path=f"/activities/{aid}"
        for stamp,expected in [("24 08:59:59","待报名"),("24 09:00:00","报名中"),
                               ("26 12:00:00","报名已截止")]:
            set_clock(app,stamp)
            if stamp.startswith("26"):
                p.driver.delete_all_cookies()
                p.login("stu01")
            p.go(path)
            assert expected in p.field("registrations-state").text, (stamp,p.find("main").text)
        p.driver.delete_all_cookies()
        p.login("admin01")
        set_clock(app,"26 14:00:00")
        p.go("/admin"+path)
        assert "进行中" in p.find("main").text
        set_clock(app,"26 16:00:00")
        p.go("/admin"+path)
        assert "查看结算条件" in p.find("main").text
        assert not p.driver.find_elements(By.CSS_SELECTOR,"[data-preview]")
    finally:
        p.driver.execute_cdp_cmd("Emulation.setTimezoneOverride",{"timezoneId":""})


def test_Q197(app,desktop):
    original.test_Q197(app,desktop)
    p=desktop
    p.go("/me/profile")
    p.find("#edit-info").click()
    field=p.find("#edit-profile textarea[name=intro]")
    field.send_keys("喜爱阅读")
    def offline(value):
        p.driver.execute_cdp_cmd("Network.emulateNetworkConditions",
            dict(offline=value,latency=0,downloadThroughput=-1,uploadThroughput=-1))
    try:
        offline(True)
        p.find("#edit-profile button.s").click()
        assert p.find("#edit-profile [role=alert]").text
        assert field.get_property("value")=="喜爱阅读"
    finally:
        offline(False)
    p.find("#edit-profile button.s").click()
    p.contains("feedback","资料已更新")
    assert scalar(app,"SELECT intro FROM users WHERE id=3")=="喜爱阅读"


def test_Q198(app,desktop):
    p=desktop
    new_activity(app,p)
    p.find("#title").send_keys("草稿自动保存")
    p.wait.until(lambda _:scalar(app,"SELECT COUNT(*) FROM activities WHERE status='draft'")==1)
    first=scalar(app,"SELECT id FROM activities")
    p.find("#location").send_keys("图书馆",Keys.TAB)
    p.wait.until(lambda _:scalar(app,"SELECT location FROM activities WHERE id=?",(first,))=="图书馆")
    p.go("/admin/activities?status=draft")
    p.driver.refresh()
    assert "草稿自动保存" in p.find("main").text
    assert scalar(app,"SELECT COUNT(*) FROM activities")==1
    assert scalar(app,"SELECT status FROM activities")=="draft"


def test_Q181(app,desktop):
    from tests.support import TOKEN, post
    load_snapshot(app,"D0")
    p=desktop
    password="Sample-login-01"
    for identity,number,details in (
        ("admin","admin098",dict(department="活动部",job="助理")),
        ("student","stu098",dict(college="甲院",major="软件",entry_year=2026,class_name="一班")),
    ):
        c=app.test_client()
        with c.session_transaction() as s:
            s["csrf_token"]=TOKEN
        data=dict(identity=identity,name="测试"+number,identifier=number,
                  mobile="13900009801" if identity=="admin" else "13900009802",
                  email=number+"@example.org",password=password,confirm=password,**details)
        payload(post(c,"/api/auth/register",data),201)

    def signin(account):
        p.driver.delete_all_cookies()
        p.login(account,password)
        p.wait.until(ec.url_to_be(p.origin+("/admin" if account.startswith("admin") else "/home")))
    signin("admin098")
    p.go("/admin/activities/new")
    p.click("activities-help")
    p.fill(FORM)
    aid=p.publish()
    set_clock(app,"26 10:00:00")
    signin("stu098")
    p.go(f"/activities/{aid}")
    p.click("registrations-submit")
    p.contains("registrations-remaining","29 / 30")
    set_clock(app,"26 14:08:00")
    signin("admin098")
    p.go(f"/admin/activities/{aid}")
    p.click("checkins-display")
    code=p.field("checkins-current").text.strip()
    signin("stu098")
    p.go(f"/activities/{aid}")
    p.attend(code)
    set_clock(app,"27 16:00:00")
    signin("admin098")
    p.go(f"/admin/activities/{aid}")
    p.settle(1,2)
    signin("stu098")
    p.go("/me/points")
    assert p.field("points-total").text=="2" and scalar(app,"SELECT COUNT(*) FROM point_records")==1
    p.find(f'a[href="/activities/{aid}?from=points"]').click()
    p.contains("activities-title",FORM["title"])


def test_Q182(app,desktop):
    load_snapshot(app,"L")
    with app.app_context(),transaction() as db:
        db.execute("UPDATE activities SET title='校友培训分享会' WHERE id=28")
    p=desktop
    p.login("stu01")
    p.go("/activities?status=open")
    p.find("input[name=q]").send_keys(" 培训 ")
    p.driver.execute_script("document.querySelector('[name=date]').value='2026-12-26'")
    submit = p.find(".student-filter button.s")
    submit.click()
    p.wait.until(ec.staleness_of(submit))
    p.wait.until(ec.url_contains("date=2026-12-26"))
    cards=p.driver.find_elements(By.CSS_SELECTOR,"a.event")
    assert [a.get_attribute("data-activity-id") for a in cards]==["26","28"]
    view=p.driver.current_url
    p.driver.execute_script("arguments[0].scrollIntoView({block:'center'})",cards[-1])
    offset=p.driver.execute_script("return scrollY")
    assert offset>0
    cards[-1].click()
    p.find(".back").click()
    p.wait.until(ec.url_to_be(view))
    p.wait.until(lambda d: abs(d.execute_script("return scrollY")-offset)<3)
    assert p.find("[name=q]").get_property("value")=="培训"
    assert p.find("[name=date]").get_property("value")=="2026-12-26"


def test_Q183(app,desktop):
    from tests.acceptance.activity_checks import lineup
    from tests.integration.test_queue_v3 import quit_one
    c,first,second,m=lineup(app)
    quit_one(app,c)
    p=desktop
    p.login("stu31")
    clock=p.find("[data-offer]")
    assert clock.get_attribute("data-deadline")==scalar(app,"SELECT held_until FROM waitlist WHERE state='held'")
    assert "15 分钟" in clock.text
    p.find("#bell-toggle").click()
    p.find("#bell-items button").click()
    p.find("#bell-content a").click()
    assert "/me/registrations?status=queue" in p.driver.current_url
    p.find("#offer-26 .btn").click()
    p.find("[data-hold]").click()
    p.contains("registrations-state","已报名")
    p.go("/home")
    assert p.find(".agenda [data-activity-id='26']")
    assert len(p.driver.find_elements(By.CSS_SELECTOR,"[data-activity-id='26']"))==1
    assert not p.driver.find_elements(By.CSS_SELECTOR,"[data-offer]")


def test_Q184(app,desktop):
    load_snapshot(app,"D3")
    p=desktop
    p.login("stu01")
    p.click("checkins-open")
    field=p.field("checkins-code")
    field.send_keys("021485",Keys.ENTER)
    p.contains("checkins-error","签到码错误")
    field.clear()
    field.send_keys("021486")
    assert not p.driver.find_element(By.ID,"checkin-error").text
    field.send_keys(Keys.ENTER)
    p.contains("feedback","签到成功")
    p.go("/me/registrations")
    p.find(".mine td:last-child a").click()
    assert "2026-12-26 14:08:00" in p.find(".participation").text
    assert scalar(app,"SELECT COUNT(*) FROM checkins")==1


def test_Q185(app,desktop):
    load_snapshot(app,"D5")
    p=desktop
    p.login("admin01")
    p.go("/admin/activities/26")
    p.click("points-preview")
    confirm=p.field("points-confirm")
    p.driver.execute_script("""
        window.writes=0;
        window.fetch=(url,opt)=>{
          if(opt.method==='POST') window.writes++;
          return new Promise((res,rej)=>opt.signal.addEventListener('abort',()=>rej(opt.signal.reason)));
        };
    """)
    start=monotonic()
    confirm.click()
    from selenium.webdriver.common.action_chains import ActionChains
    ActionChains(p.driver).send_keys(Keys.ESCAPE,Keys.ENTER).perform()
    p.driver.execute_script("arguments[0].click();arguments[0].click()",confirm)
    assert not confirm.is_enabled()
    WebDriverWait(p.driver,14).until(lambda _: "核实" in confirm.text)
    assert monotonic()-start>=9.8
    WebDriverWait(p.driver,19).until(lambda _: "重新查询" in p.field("points-preview").text)
    assert p.driver.execute_script("return writes")==1
    assert scalar(app,"SELECT COUNT(*) FROM point_records")==0


def test_Q187(app,desktop):
    load_snapshot(app,"D1")
    with app.app_context(),transaction() as db:
        db.execute("UPDATE activities SET title=?,description=? WHERE id=26",
                   ("培训"*50,"活动说明"*499+"完整末段"))
    p=desktop
    p.login("stu01")
    p.go("/activities/26")
    assert len(p.field("activities-title").text)==100
    lead=p.find(".detail p.lead")
    assert len(lead.text)==2000 and lead.text.endswith("完整末段")
    assert p.driver.execute_script("""
        window.scrollTo(0,document.documentElement.scrollHeight);
        const text=arguments[0].getBoundingClientRect(), action=arguments[1].getBoundingClientRect();
        return document.documentElement.scrollWidth<=innerWidth &&
            text.right<=action.left && text.bottom<=innerHeight &&
            action.top>=0 && action.bottom<=innerHeight &&
            arguments[1].contains(document.elementFromPoint(action.x+action.width/2,action.y+action.height/2));
    """,lead,p.field("registrations-submit"))


def test_Q188(app,desktop):
    load_snapshot(app,"D3")
    p=desktop
    p.login("stu01")
    p.click("checkins-open")
    field=p.field("checkins-code")
    field.send_keys("021485",Keys.ENTER)
    p.contains("checkins-error","签到码错误")
    for w,h in ((1366,768),(1024,600),(1440,900)):
        p.driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",
            dict(width=w,height=h,deviceScaleFactor=1,mobile=False))
        for testid in ("checkins-code","checkins-error","checkins-submit"):
            assert p.driver.execute_script("""
              arguments[0].scrollIntoView({block:'center'});
              const r=arguments[0].getBoundingClientRect();
              return r.bottom<=innerHeight && r.top>=0 && r.left>=0 && r.right<=innerWidth;
            """,p.field(testid))
    field.clear()
    field.send_keys("021486")
    p.click("checkins-submit")
    p.contains("feedback","签到成功")


def test_Q190(app,desktop):
    load_snapshot(app,"D3")
    set_clock(app,"26 14:29:59")
    p=desktop
    p.login("stu01")
    p.go("/activities/26")
    p.click("checkins-open")
    p.field("checkins-code")
    set_clock(app,"26 14:30:00")
    p.wait.until(ec.invisibility_of_element_located((By.ID,"checkin-dialog")))
    first=p.driver.current_window_handle
    p.driver.switch_to.new_window("tab")
    p.driver.close()
    p.driver.switch_to.window(first)
    p.contains("registrations-state","未签到")
    assert not p.driver.find_elements(By.CSS_SELECTOR,"[data-attend]")
    assert scalar(app,"SELECT COUNT(*) FROM checkins")==0


def test_Q191(app,desktop):
    p=desktop
    load_snapshot(app,"D6")
    p.login("stu01")
    p.go("/me/points")
    assert p.field("points-total").text=="7"
    first=p.driver.current_window_handle
    p.driver.switch_to.new_window("tab")
    p.go("/home")
    p.logout()
    p.driver.back()
    p.wait.until(ec.url_to_be(p.origin+"/login"))
    p.driver.close()
    p.driver.switch_to.window(first)
    p.go("/me/points")
    p.wait.until(ec.url_to_be(p.origin+"/login"))
    assert not p.driver.find_elements(By.CSS_SELECTOR,"[data-testid=points-total]")
    assert "测试学生01" not in p.find("body").text
    p.login("stu01")
    p.go("/me/points")
    assert p.field("points-total").text=="7"


def test_Q194(app,desktop):
    p=desktop
    load_snapshot(app,"D0")
    p.go("/register")
    d=p.driver
    number=p.find("[name=identifier]")
    number.send_keys("202608988",Keys.TAB)
    name=p.find("[name=name]")
    assert d.switch_to.active_element==name
    name.send_keys(Keys.ENTER)
    assert d.switch_to.active_element==name and name.get_property("validationMessage")
    name.send_keys("测试学生",Keys.ENTER)
    for key,value in [("college","示例学院"),("major","示例专业"),("entry_year","2026"),
                      ("class_name","一班"),("gender",""),("mobile","13900004990"),
                      ("email","check194@example.org")]:
        el=p.find(f"[name={key}]")
        assert el==d.switch_to.active_element
        el.send_keys(value,Keys.ENTER if key=="email" else Keys.TAB)
    password="Sample-login-01"
    # 邮箱回车会触发异步预检，等页面切换后再核对真实焦点。
    password_field = p.find("[name=password]")
    p.wait.until(lambda driver: driver.switch_to.active_element == password_field)
    password_field.send_keys(password,Keys.TAB)
    confirm = p.find("[name=confirm]")
    p.wait.until(lambda driver: driver.switch_to.active_element == confirm)
    confirm.send_keys(password,Keys.ENTER)
    p.field("auth-password").send_keys(password,Keys.ENTER)
    p.wait.until(ec.url_to_be(p.origin+"/home"))
    assert scalar(app,"SELECT COUNT(*) FROM users WHERE name='测试学生'")==1


def test_Q195(app,desktop):
    from tests.acceptance.activity_full_checks import conflict_fixture
    conflict_fixture(app)
    p=desktop
    p.login("stu01")
    p.go("/activities/28")
    button=p.field("registrations-submit")
    button.send_keys(Keys.ENTER)
    p.find("#confirm-register").send_keys(Keys.ESCAPE)
    p.wait.until(lambda d:d.switch_to.active_element==button)
    count="SELECT COUNT(*) FROM registrations WHERE activity_id=28"
    assert scalar(app,count)==0
    button.send_keys(Keys.ENTER)
    p.find("#confirm-register").send_keys(Keys.ENTER)
    p.contains("registrations-state","已报名")
    assert scalar(app,count)==1


def test_Q199(app,desktop):
    from selenium.webdriver.support.ui import Select
    p=desktop
    load_snapshot(app,"D1")
    p.login("admin01")
    p.go("/admin/attendance?activity_id=26&state=present")
    assert "暂无匹配记录" in p.find("main").text
    Select(p.find("#roster [name=state]")).select_by_value("active")
    p.find("#roster button").click()
    assert "测试学生" in p.find(".roster").text
    p.go("/admin/notices?activity_id=26&compose=1")
    assert not p.driver.find_elements(By.CSS_SELECTOR,"#notice-compose [name=kind] option[value=campus]")
    field=Select(p.find("#notice-compose [name=scope]"))
    button=p.find("#notice-compose .actions .s")
    field.select_by_value("present")
    p.wait.until(lambda _: not button.is_enabled())
    field.select_by_value("all")
    p.wait.until(lambda _:button.is_enabled())
    assert scalar(app,"SELECT COUNT(*) FROM notifications")==0


def test_Q057_cover(app, desktop, tmp_path):
    from PIL import Image
    p=desktop
    new_activity(app,p)
    p.fill(FORM)
    valid=tmp_path/"red.jpg"
    Image.new("RGB",(160,90),"red").save(valid)
    over=tmp_path/"over.jpg"
    over.write_bytes(valid.read_bytes()+b"0"*5000001)
    invalid=tmp_path/"invalid.jpg"
    invalid.write_text("invalid",encoding="utf8")
    input_file=p.find("#cover")
    input_file.send_keys(str(valid))
    p.wait.until(lambda _:p.find("#cover-image").get_attribute("src").startswith("blob:"))
    original_url=p.find("#cover-image").get_attribute("src")
    for name in (over,invalid):
        input_file.send_keys(str(name))
        assert p.find("#cover-error").text
        assert p.find("#cover-image").get_attribute("src")==original_url
        assert p.driver.execute_script("return arguments[0].files[0].name",input_file)==valid.name
    p.click("activities-publish")
    assert p.find("#review img").get_attribute("src")==original_url
    p.click("activities-confirm")
    p.contains("activities-title",FORM["title"])
    cover=p.find("img[alt='活动封面']")
    p.wait.until(lambda d:d.execute_script("return arguments[0].naturalWidth===1280",cover))
    assert p.driver.execute_script("""
      const ctx=document.createElement('canvas').getContext('2d');
      ctx.drawImage(arguments[0],0,0,1,1);
      const [r,g,b]=ctx.getImageData(0,0,1,1).data;
      return r>245 && g<10 && b<10;
    """,cover)
