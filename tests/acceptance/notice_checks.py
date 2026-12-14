"""从仓库根目录运行 python -m pytest tests/acceptance/notice_checks.py。"""
import pytest
from tests.e2e.conftest import live, browser
from tests.conftest import app, set_clock
from tests.support import ADMIN, REG, TOKEN, client, payload, post, scalar, rows
from tests.integration.test_delivery_boundaries import DATA, publish, MESSAGES, NOTICES
from app.db import get_db
from app.notices.plans import scan


def test_q121(app):
    m=client(app,"L","M1")
    target=dict(DATA,activity_id=28,scope="promo")
    payload(post(m,NOTICES+"/preview",target),404,"RES01")
    assert publish(client(app,user="M2"),target)["count"]==32


def test_q124(app):
    m=client(app,"D4","M1")
    with app.app_context():
        get_db().execute("DELETE FROM checkins WHERE registration_id IN (SELECT id FROM registrations WHERE student_id=30)")
    set_clock(app,"26 14:20:00")
    result=publish(m,dict(DATA,scope="selected",students=["stu01","stu28","stu01","stu31"]))
    assert result["count"]==2
    assert scalar(app,"SELECT count(*) FROM recipients WHERE user_id IN (3,30)")==2


def test_q125(app):
    m=client(app,"D0","M1")
    fields=dict(college="甲院",major="甲专业",entry_year="2025",class_name="一班")
    with app.app_context():
        db=get_db()
        db.execute("INSERT INTO grants(user_id,scope,capability,valid_from) VALUES(1,'甲院','college','2020-01-01')")
        for (k,v),n in zip(fields.items(),[28,24,20,16]):
            db.execute(f"UPDATE users SET {k}=? WHERE role='student' AND id<=?",(v,n+2))
    filters={}
    for (k,v),n in zip(fields.items(),[28,24,20,16]):
        filters[k]=v
        result=payload(post(m,NOTICES+"/audience",dict(kind="college",filters=filters)))
        assert result["count"]==n==len(result["labels"])
        assert [label[-4:] for label in result["labels"]]==[f"tu{i:02}" for i in range(1,n+1)]


@pytest.mark.parametrize("event",["withdraw","cancel","transfer"])
def test_q133_135(app,event):
    m=client(app,"D1","M1")
    target=dict(DATA,planned_at="2026-12-26T11:00")
    preview=payload(post(m,NOTICES+"/preview",target))
    plan=payload(post(m,NOTICES,dict(target,preview_token=preview["preview_token"])))
    set_clock(app,"26 10:30:00")
    base = "/api/admin/activities/26"
    assert not scalar(app,"SELECT count(*) FROM recipients")
    if event=="withdraw":
        leave(app)
    elif event=="cancel":
        data=dict(version=1,reason="天气原因取消")
        token=payload(post(m,base+"/cancel-preview",data))["preview_token"]
        assert payload(post(m,base+"/cancel",dict(data,preview_token=token)))["count"]==18
        assert scalar(app,"SELECT count(*) FROM recipients")==18
    else:
        t=payload(post(m,base+"/transfers",dict(receiver_id=2,reason="轮岗")))
        payload(post(client(app,user="M2"),f"/api/admin/transfers/{t['transfer_id']}/decision",dict(action="accept")))
    set_clock(app,"26 11:00:00")
    with app.app_context():
        scan()
        assert scalar(app,"SELECT state FROM dispatch_plans")=="review"
        assert not scalar(app,"SELECT count(*) FROM notifications WHERE event_key LIKE 'dispatch:%'")
    if event=="withdraw":
        assert publish(m,dict(DATA,draft_id=plan["plan_id"]))["count"]==17


def test_q136_139(app):
    m=client(app,"D1","M1")
    s=client(app,user="S02")
    nid=publish(m,DATA)["notice_id"]
    path=NOTICES+"/"+str(nid)
    entry=MESSAGES+"/"+str(nid)
    payload(post(s,entry+"/read"))
    assert payload(post(m,path+"/remind"))["count"]==17
    assert not scalar(app,"SELECT count(*) FROM recipients WHERE user_id=4 AND notice_id<>?",(nid,))
    payload(post(m,path+"/remind"),409,"MSG03")
    set_clock(app,"27 09:59:00")
    payload(post(m,path+"/remind"),409,"MSG03")
    set_clock(app,"27 10:00:00")
    assert payload(post(m,path+"/remind"))["count"]==17
    new=publish(m,dict(DATA,parent_id=nid,title="更正"))
    assert scalar(app,"SELECT parent_id FROM notifications WHERE id=?",(new["id"],))==nid
    s3=client(app,user="S03")
    top=payload(s3.get(MESSAGES))["through_id"]
    result=payload(post(s3,MESSAGES+"/read-all",dict(kind="activity",through_id=top)))
    assert result["changed"]==2 and result["unread_count"]==2
    assert payload(s3.get(MESSAGES+"?kind=activity&unread=1"))["total"]==0
    assert payload(s3.get(MESSAGES+"?kind=system&unread=1"))["total"]==2
    payload(post(m,path+"/withdraw"))
    assert scalar(app,"SELECT count(*) FROM audit_logs WHERE action='withdraw' AND target_id=?",(str(nid),))==1
    assert "通知已撤回" in s.get("/me/messages").text
    payload(s.get(entry),404,"RES01")
    payload(post(m,path+"/remind"),409,"MSG03")


def leave(app):
    rid=scalar(app,"SELECT id FROM registrations WHERE student_id=4")
    payload(post(client(app,user="S02"),f"{REG}/{rid}/withdraw"))


def test_q122_q126_q128_q138(app):
    from tests.integration.test_notices_v2 import send
    m=client(app,"D1","M1")
    target=payload(post(m,NOTICES+"/preview",DATA))
    body=dict(DATA,preview_token=target["preview_token"])
    first=payload(send(m,body,key="once"),201)
    assert first["count"]==18
    assert payload(send(m,body,key="once"))["id"]==first["id"]
    payload(post(m,NOTICES+"/preview",dict(kind="campus",title="标题",body="正文")),403,"AUTH03")
    leave(app)
    student=client(app,user="S01")
    payload(post(student,REG),201)
    assert scalar(app,"SELECT count(*) FROM recipients WHERE notice_id=?",(first["id"],))==18
    assert not scalar(app,"SELECT count(*) FROM recipients WHERE notice_id=? AND user_id=3",(first["id"],))
    system=scalar(app,"SELECT id FROM notifications WHERE event_key LIKE 'registered:%'")
    payload(post(m,f"{NOTICES}/{system}/withdraw"),404,"RES01")
    assert payload(student.get(f"{MESSAGES}/{system}"))["title"]=="报名成功"
    payload(post(m,NOTICES,body),409,"REV02")
    second=publish(m,DATA)
    assert second["count"]==18
    assert [r[0] for r in rows(app,"SELECT user_id FROM recipients WHERE notice_id=? ORDER BY user_id",
                               (second["id"],))]==[3,*range(5,22)]


def test_q130(app):
    m=client(app,"D1","M1")
    student=client(app,user="S02")
    first=publish(m,DATA)
    payload(post(student,MESSAGES+"/read-all",{"through_id":first["id"]}))
    publish(m,DATA)
    publish(m,DATA)
    limit=payload(student.get(MESSAGES))["through_id"]
    third=publish(m,DATA)
    result=payload(post(student,MESSAGES+"/read-all",{"through_id":limit}))
    assert (result["changed"],result["unread_count"])==(2,1)
    assert payload(student.get(MESSAGES+"?unread=1"))["items"][0]["id"]==third["id"]
    assert payload(client(app,user="S03").get(MESSAGES))["unread_count"]==4


def test_q140(app):
    from tests.integration.test_admin_edit import edit_values
    from tests.integration.test_admin_publish import _preview
    m=client(app,"D1","M1")
    token=payload(post(m,NOTICES+"/preview",DATA))["preview_token"]
    payload(post(m,NOTICES,dict(DATA,body="修改正文",preview_token=token)),409,"REV02")
    update=dict(edit_values(app),location="体育场")
    before=rows(app,"SELECT * FROM activities")
    preview=_preview(m,dict(update,activity_id=26)).json["data"]["preview_token"]
    with app.app_context():
        get_db().execute("""CREATE TRIGGER fail_recipient BEFORE INSERT ON recipients WHEN NEW.user_id=6
                        BEGIN SELECT RAISE(ABORT,'simulated recipient error'); END""")
    result=m.post(ADMIN+"/26",data=dict(update,csrf_token=TOKEN,request_key="q140",preview_token=preview))
    assert result.status_code==500
    assert rows(app,"SELECT * FROM activities")==before
    for table in ("notifications","recipients","revisions","request_receipts"):
        assert scalar(app,f"SELECT count(*) FROM {table}")==0


def test_q127_q132(app,live,browser):
    from selenium.webdriver.support.ui import Select
    from tests.conftest import load_snapshot
    from tests.e2e.test_flows import Page
    load_snapshot(app,"D1")
    browser.get(live)
    browser.delete_all_cookies()
    p=Page(browser, live)
    p.login("admin01")
    p.go("/admin/notices?activity_id=26&compose=1")
    def field(name):
        return p.find(f"#notice-compose [name={name}]")
    title,body=field("title"),field("body")
    title.send_keys("安排")
    body.send_keys("提前十分钟到场")
    scope=Select(field("scope"))
    scope.select_by_value("present")
    p.wait.until(lambda _: "没有接收人" in p.find("#target-count").text)
    preview=p.find("#notice-compose .actions .s")
    assert not preview.is_enabled() and body.get_attribute("value")=="提前十分钟到场"
    scope.select_by_value("all")
    p.wait.until(lambda _: preview.is_enabled())
    for f in (title,body):
        text=f.get_attribute("value")
        f.clear()
        preview.click()
        assert not browser.execute_script("return document.querySelector('#notice-preview').open")
        assert not browser.execute_script("return arguments[0].checkValidity()",f)
        f.send_keys(text)
    p.find("#draft").click()
    p.find("[data-plan]").click()
    assert field("title").get_attribute("value")=="安排"
    assert field("body").get_attribute("value")=="提前十分钟到场"
    browser.execute_script("""
        arguments[0].value='2026-12-26T11:00';
        arguments[0].dispatchEvent(new Event('input',{bubbles:true}));
    """,field("planned_at"))
    p.wait.until(lambda _: p.find("#notice-compose .actions .s").is_enabled())
    p.find("#notice-compose .actions .s").click()
    p.find("#notice-preview .actions .s").click()
    p.wait.until(lambda _: scalar(app,"SELECT count(*) FROM dispatch_plans WHERE state='scheduled'")==1)
    with app.app_context():
        set_clock(app,"26 10:59:59")
        scan()
        assert scalar(app,"SELECT count(*) FROM recipients")==0
        set_clock(app,"26 11:00:00")
        scan()
        scan()
        assert scalar(app,"SELECT count(*) FROM recipients")==18
        assert scalar(app,"SELECT count(*) FROM notifications")==1
