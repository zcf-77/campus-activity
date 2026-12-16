"""账户补充回归。每例只写 pytest 临时数据库。"""
from tests.conftest import app, set_clock, PASSWORD, load_snapshot
from tests.support import TOKEN, client, post, scalar, payload
from tests.integration.test_students_v2 import headers
from app.db import get_db


def guest(app):
    c=app.test_client()
    with c.session_transaction() as session:
        session["csrf_token"]=TOKEN
    return c


def profile(role="student"):
    fields=dict(department="测试部",job="活动负责人") if role=="admin" else dict(college="甲院",major="甲专业",entry_year=2025,class_name="一班")
    return dict(identity=role,name="注册用户",identifier="00123",mobile="13900000009",
                email="a@example.org",password="River!Beacon76",confirm="River!Beacon76",**fields)


def login(c,account,password=PASSWORD):
    return post(c,"/api/auth/login",dict(identifier=account,password=password))


def add_grant(app,cap,scope=""):
    with app.app_context():
        return get_db().execute("INSERT INTO grants(user_id,capability,scope,valid_from) VALUES(1,?,?,'2020-01-01')",(cap,scope)).lastrowid


def test_q002(app):
    load_snapshot(app,"D0")
    c=guest(app)
    d=profile("admin")
    uid=payload(post(c,"/api/auth/register",d),201)["user_id"]
    assert payload(login(c,d["identifier"],d["password"]))["next"]=="/admin"
    assert c.get("/admin").status_code==200
    assert scalar(app,f"SELECT role FROM users WHERE id={uid}")=="admin"
    assert not scalar(app,f"SELECT count(*) FROM grants WHERE user_id={uid}")
    assert not scalar(app,f"SELECT count(*) FROM admin_grants WHERE admin_id={uid}")
    assert c.get("/api/admin/admins").status_code==403


def test_q005(app):
    load_snapshot(app,"D0")
    c=guest(app)
    for role in ("student","admin"):
        for k,v in [("name",""),("identifier",""),("mobile",""),("email",""),("mobile","123"),("email","abc")]:
            r=post(c,"/api/auth/register",{**profile(role),k:v})
            payload(r,422,"USR01")
            assert k in r.json["errors"]
    assert scalar(app,"SELECT count(*) FROM users")==34


def test_q008(app):
    load_snapshot(app,"D0")
    c=guest(app)
    for i,p in enumerate((" "*12,"a"*11,"Kite8!Fern74",("Kite8!Fern74"*6)[:64],"a"*65,"m"*15)):
        d=dict(profile(),identifier=f"S{i}",email=f"{i}@example.org",mobile=f"1390000000{i}",
               password=p,confirm=p if i!=5 else p+"x")
        r=post(c,"/api/auth/register",d)
        if i in (2,3):
            payload(r,201)
        else:
            payload(r,422,"USR02")
    assert scalar(app,"SELECT count(*) FROM users")==36


def test_q014(app):
    load_snapshot(app,"D0")
    c=guest(app)
    with app.app_context():
        get_db().execute("UPDATE users SET mobile='13900000001' WHERE id=3")
    d=dict(identifier="stu01",channel="mobile")
    for i in (0,1):
        payload(post(c,"/api/recovery/challenges",d))
        code=payload(c.get("/api/demo/inbox"))
        if not i:
            set_clock(app,"24 08:05:00")
        else:
            for _ in range(5):
                wrong=f"{(int(code['code'])+1)%1000000:06d}"
                payload(post(c,"/api/recovery/verify",dict(code,code=wrong)),422,"AUTH09")
        payload(post(c,"/api/recovery/verify",code),422,"AUTH09")
    assert scalar(app,"SELECT count(*) FROM challenges WHERE status='verified'")==0


def test_q016(app):
    load_snapshot(app,"D0")
    add_grant(app,"college","甲院")
    for admin in (True,False):
        account="admin01" if admin else "stu01"
        c=client(app,user="M1" if admin else "S01")
        org=dict(department="乙院",job="教师") if admin else dict(college="乙院",major="乙专业",class_name="二班",entry_year=2025)
        fields=dict(name="新姓名",gender="女",intro="新简介",**org)
        v=1
        for k,value in fields.items():
            v=payload(c.patch("/api/me/profile",json={"version":v,k:value},headers=headers()))["version"]
        c.post("/logout",data={"csrf_token":TOKEN})
        new=guest(app)
        payload(login(new,account))
        page=new.get("/admin/profile" if admin else "/me/profile")
        assert page.status_code==200 and all(str(val) in page.text for val in fields.values())
    assert not scalar(app,"SELECT count(*) FROM tickets")
    assert scalar(app,"SELECT group_concat(scope) FROM grants WHERE user_id=1")=="甲院"


def test_q031(app):
    c=client(app,"D1","M1")
    add_grant(app,"college","甲院")
    with app.app_context():
        get_db().execute("UPDATE users SET college='乙院' WHERE id=3")
    payload(c.patch("/api/me/profile",json={"version":1,"department":"乙院"},headers=headers()))
    assert scalar(app,"SELECT department FROM users WHERE id=1")=="乙院"
    body=dict(kind="college",filters={"college":"乙院"},title="通知",body="活动通知")
    payload(post(c,"/api/admin/notices/preview",body),403,"AUTH03")
    assert not scalar(app,"SELECT count(*) FROM recipients")


def test_q035(app):
    reviewer=client(app,"D0","M1")
    add_grant(app,"system")
    c=guest(app)
    old=client(app,user="S01")
    assert not scalar(app,"SELECT coalesce(email,mobile) FROM users WHERE id=3")
    req=payload(post(c,"/api/recovery/tickets",dict(identifier="stu01",reason="无联系渠道")),201)
    payload(post(reviewer,f"/api/admin/reviews/{req['id']}/decision",dict(action="approve",version=1,comment="已核实")))
    result=payload(post(c,"/api/recovery/status",dict(credential=req["credential"])))
    assert result["state"]=="approved"
    code=payload(c.get("/api/demo/inbox"))
    assert code["code"]==result["code"]
    token=payload(post(c,"/api/recovery/verify",code))
    new="ResetAccount123"
    payload(post(c,"/api/recovery/reset",dict(token,new_password=new,confirm_password=new)))
    assert old.get("/api/me/sessions").status_code==401
    payload(login(guest(app),"stu01"),422,"AUTH02")
    assert payload(login(guest(app),"stu01",new))["next"]=="/home"


def test_q036(app):
    load_snapshot(app,"D0")
    c=guest(app)
    for _ in range(5):
        payload(login(c,"stu01","wrong"),422,"AUTH02")
    set_clock(app,"24 08:14:59")
    r=login(c,"stu01")
    payload(r,429,"AUTH08")
    assert "2026-12-24 08:15:00" in r.json["message"]
    set_clock(app,"24 08:15:00")
    assert payload(login(c,"stu01"))["next"]=="/home"


def test_q040(app):
    m=client(app,"D0","M1")
    gid=add_grant(app,"system")
    payload(m.delete(f"/api/admin/grants/{gid}",json={},headers=headers()),403,"AUTH03")
    payload(post(m,"/api/admin/admins/1/status",dict(enabled=False,version=1)),403,"AUTH03")
    assert scalar(app,"SELECT count(*) FROM grants g JOIN users u ON u.id=g.user_id WHERE g.capability='system' AND g.revoked_at IS NULL AND u.enabled=1")==1


def test_q007(app):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    existing=client(app,"D0")
    new=guest(app)
    d=profile()
    gate=Barrier(2)
    def compete(register):
        gate.wait(timeout=10)
        if register:
            return post(new,"/api/auth/register",d)
        return existing.patch("/api/me/profile",json=dict(mobile=d["mobile"],current_password=PASSWORD,version=1),headers=headers())
    with ThreadPoolExecutor(2) as pool:
        create,edit=pool.map(compete,[True,False])
    assert (create.status_code,edit.status_code) in ((201,409),(409,200))
    assert scalar(app,"SELECT count(*) FROM users WHERE mobile='13900000009'")==1
    good,bad=(d["password"],PASSWORD) if create.status_code==201 else (PASSWORD,d["password"])
    assert payload(login(guest(app),d["mobile"],good))["next"]=="/home"
    payload(login(guest(app),d["mobile"],bad),422,"AUTH02")


def test_q029(app):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    a=client(app,"D0","M1")
    b=client(app,user="M2")
    add_grant(app,"system")
    with app.app_context():
        get_db().execute("INSERT INTO grants(user_id,capability,valid_from) VALUES(2,'system','2020-01-01')")
    d=profile("admin")
    c=guest(app)
    uid=payload(post(c,"/api/auth/register",d),201)["user_id"]
    payload(login(c,d["identifier"],d["password"]))
    with c.session_transaction() as session:
        session["csrf_token"]=TOKEN
    tid=payload(post(c,"/api/me/tickets",dict(capability="college",scope="法学院",reason="学院管理")))["id"]
    gate=Barrier(2)
    def compete(pair):
        actor,action=pair
        gate.wait(timeout=10)
        return post(actor,f"/api/admin/reviews/{tid}/decision",dict(action=action,comment="核实",version=1))
    with ThreadPoolExecutor(2) as pool:
        approved,rejected=pool.map(compete,[(a,"approve"),(b,"reject")])
    assert sorted([approved.status_code,rejected.status_code])==[200,409]
    conflict = approved if approved.status_code==409 else rejected
    assert "刷新" in conflict.json["message"]
    is_approved=approved.status_code==200
    assert scalar(app,f"SELECT state FROM tickets WHERE id={tid}")==("approved" if is_approved else "rejected")
    assert scalar(app,f"SELECT count(*) FROM grants WHERE user_id={uid} AND scope='法学院'")==int(is_approved)
    assert scalar(app,f"SELECT count(*) FROM ticket_events WHERE ticket_id={tid}")==1


def test_q174(app):
    load_snapshot(app,"D0")
    with app.app_context():
        get_db().execute("UPDATE users SET dual=1 WHERE id=1")
    c=guest(app)
    assert payload(login(c,"admin01"))["next"]=="/choose"
    assert c.get("/admin").location=="/choose"
    with c.session_transaction() as s:
        token=s["csrf_token"]
    assert c.post("/choose",data=dict(role="admin",csrf_token=token)).location=="/admin"
    assert "/admin/activities" in c.get("/admin").text
    with c.session_transaction() as s:
        admin_token=s["csrf_token"]
    assert admin_token!=token
    assert payload(c.post("/api/auth/switch",json=dict(role="student"),headers={"X-CSRF-Token":admin_token}))["next"]=="/home"
    page=c.get("/home")
    assert page.status_code==200 and "/admin/activities" not in page.text
    with c.session_transaction() as s:
        assert s["csrf_token"]!=admin_token
    assert c.post("/admin/activities",data=dict(csrf_token=admin_token,title="旧页")).status_code==403
    assert not scalar(app,"SELECT count(*) FROM activities")


def test_q173(app):
    c=client(app,"D1","M1")
    add_grant(app,"college","甲院")
    with app.app_context():
        get_db().execute("UPDATE users SET college='甲院' WHERE id IN (4,5)")
    for i in (1,2):
        body=dict(kind="college",filters={"college":"甲院"},title=f"通知{i}",body="通知正文")
        preview=payload(post(c,"/api/admin/notices/preview",body))
        assert preview["count"]==3-i
        payload(post(c,"/api/admin/notices",dict(body,preview_token=preview["preview_token"])),201)
        if i==1:
            payload(client(app,user="S02").patch("/api/me/profile",json=dict(version=1,college="乙院"),headers=headers()))
    assert scalar(app,"SELECT group_concat(n.title) FROM recipients r JOIN notifications n ON r.notice_id=n.id WHERE r.user_id=4")=="通知1"
    assert scalar(app,"SELECT count(*) FROM registrations WHERE student_id=4 AND withdrawn_at IS NULL")==1


def test_q024(app):
    import json,re
    admin=client(app,"D0","M1")
    add_grant(app,"system")
    def create(kind,name,parent=None):
        return post(admin,"/api/admin/units",dict(kind=kind,name=name,parent_id=parent))
    college=payload(create("college","甲院"))["id"]
    other=payload(create("college","乙院"))["id"]
    major=payload(create("major","甲专业",college))["id"]
    grade=payload(create("grade","2025",major))["id"]
    group=payload(create("class","一班",grade))["id"]
    page=guest(app).get("/register")
    assert page.status_code==200 and 'name="entry_year"' in page.text
    rows=json.loads(re.search(r'<script id="units" type="application/json">(.*?)</script>',page.text,re.S)[1])
    assert [v["id"] for v in rows if v["kind"]=="major" and v["parent_id"]==college]==[major]
    assert [v["id"] for v in rows if v["kind"]=="grade" and v["parent_id"]==major]==[grade]
    assert [v["id"] for v in rows if v["kind"]=="class" and v["parent_id"]==grade]==[group]
    assert not any(v["parent_id"]==other and v["id"]==major for v in rows)


def test_q162(app):
    from tests.support import REG
    load_snapshot(app,"D1")
    assert not scalar(app,"SELECT college FROM users WHERE account='stu01'")
    c=guest(app)
    assert payload(login(c,"stu01"))["next"]=="/home"
    with c.session_transaction() as s:
        s["csrf_token"]=TOKEN
    assert payload(post(c,REG),201)["remaining"]==11
    payload(c.patch("/api/me/profile",json=dict(version=1,college="甲院",major="甲专业",entry_year=2025,class_name="一班"),headers=headers()))
    page=c.get("/me/profile")
    assert page.status_code==200 and "甲院" in page.text and "甲专业" in page.text
    assert scalar(app,"SELECT count(*) FROM registrations WHERE activity_id=26 AND student_id=3 AND withdrawn_at IS NULL")==1
