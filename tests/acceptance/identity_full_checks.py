"""阶段九账号、权限、资料与找回验收，使用独立临时数据库。"""
from io import BytesIO
from openpyxl import Workbook
from app.db import get_db
from app.students.sheet import TITLES
from tests.conftest import app, load_snapshot, set_clock, PASSWORD
from tests.acceptance.account_checks import guest, profile, login, add_grant
from tests.integration.test_students_v2 import headers
from tests.integration.test_account_boundaries import accounts, raw_file, upload
from tests.support import client, payload, post, scalar, page, TOKEN, FORM

REGISTER="/api/auth/register"
PROFILE="/api/me/profile"
RESET="/api/recovery/"
TICKETS="/api/me/tickets"
NOTICES="/api/admin/notices"
STUDENTS="/api/admin/students"
UNITS="/api/admin/units"


def signup(app,d):
    c=guest(app)
    uid=payload(post(c,REGISTER,d),201)["user_id"]
    dest="/home" if d["identity"]=="student" else "/admin"
    assert payload(login(c,d["identifier"],d["password"]))["next"]==dest
    assert c.get(dest).status_code==200
    return c,uid


def test_q001(app):
    load_snapshot(app,"D0")
    d=profile()
    c,uid=signup(app,d)
    text=page(c,"/me/profile")
    assert all(str(v) in text for k,v in d.items() if k not in ("identity","password","confirm"))
    assert not scalar(app,"SELECT gender FROM users WHERE id=?",(uid,))
    assert not scalar(app,"SELECT count(*) FROM tickets")


def test_q004(app):
    load_snapshot(app,"D0")
    count=scalar(app,"SELECT count(*) FROM units")
    d=dict(profile(),college="自填学院",major="自填专业",entry_year=2024,class_name="自填班级")
    _,uid=signup(app,d)
    again=guest(app)
    payload(login(again,d["identifier"],d["password"]))
    text=page(again,"/me/profile")
    assert all(str(d[k]) in text for k in ("college","major","entry_year","class_name"))
    assert scalar(app,"SELECT count(*) FROM units")==count
    assert not scalar(app,"SELECT count(*) FROM grants WHERE user_id=?",(uid,))
    assert again.get("/admin").status_code==403


def test_q006(app):
    load_snapshot(app,"D0")
    admin=dict(profile("admin"),identifier="staff9",mobile="13900000001",email="teacher@example.org")
    student=profile()
    for d in (admin,student):
        signup(app,d)
    for identity,k,conflict in (("admin","identifier",student["identifier"]),
                                ("student","mobile",admin["mobile"]),("student","email",admin["email"].upper())):
        body=dict(profile(identity),identifier="new9",mobile="13900000002",email="other@example.org")
        body[k]=conflict
        payload(post(guest(app),REGISTER,body),409,"USR03")
    assert scalar(app,"SELECT count(*) FROM users")==36
    for d in (admin,student):
        payload(login(guest(app),d["identifier"],d["password"]))


def test_q009(app):
    load_snapshot(app,"D0")
    for role,num,url in (("admin",1,"/admin"),("student",2,"/home")):
        d=dict(profile(role),identifier=f"000{num}",mobile=f"1390000000{num}",email=f"u{num}@example.org")
        _,uid=signup(app,d)
        for k in ("identifier","mobile","email"):
            c=guest(app)
            assert payload(login(c,d[k],d["password"]))["next"]==url
            with c.session_transaction() as s:
                assert s["user_id"]==uid


def challenge(app):
    load_snapshot(app,"D0")
    c=guest(app)
    with app.app_context():
        get_db().execute("UPDATE users SET mobile='13900000001' WHERE id=3")
    req=dict(identifier="stu01",channel="mobile")
    payload(post(c,RESET+"challenges",req))
    return c,req,payload(c.get("/api/demo/inbox"))


def test_q012(app,monkeypatch):
    monkeypatch.setattr("app.accounts.recovery.secrets.randbelow",lambda _:12345)
    c,_,code=challenge(app)
    assert code["code"]=="012345"
    set_clock(app,"24 08:04:59")
    grant=payload(post(c,RESET+"verify",code))
    password="Cedar-Spring791"
    payload(post(c,RESET+"reset",dict(grant,new_password=password,confirm_password=password)))
    payload(post(guest(app),RESET+"verify",code),422,"AUTH09")
    payload(login(guest(app),"stu01"),422,"AUTH02")
    payload(login(guest(app),"stu01",password))


def test_q013(app):
    c,d,old=challenge(app)
    set_clock(app,"24 08:00:59")
    payload(post(c,RESET+"challenges",d),422,"AUTH09")
    assert payload(c.get("/api/demo/inbox"))==old
    set_clock(app,"24 08:01:00")
    payload(post(c,RESET+"challenges",d))
    new=payload(c.get("/api/demo/inbox"))
    assert old["challenge_id"]!=new["challenge_id"]
    payload(post(c,RESET+"verify",old),422,"AUTH09")
    assert payload(post(c,RESET+"verify",new))["token"]


def test_q015(app):
    c,_,code=challenge(app)
    other=guest(app)
    payload(other.get("/api/demo/inbox"),422,"AUTH09")
    payload(post(other,RESET+"verify",code),422,"AUTH09")
    token=payload(post(c,RESET+"verify",code))
    d=dict(token,identifier="stu02",new_password="Cedar-Spring791",confirm_password="Cedar-Spring791")
    payload(post(c,RESET+"reset",d),400,"REQ01")
    payload(login(guest(app),"stu02"))
    payload(login(guest(app),"stu02",d["new_password"]),422,"AUTH02")


def test_q017(app):
    load_snapshot(app,"D1")
    for user,uid,account in (("M1",1,"admin01"),("S02",4,"stu02")):
        c=client(app,user=user)
        with app.app_context():
            get_db().execute("UPDATE users SET mobile=?,email=? WHERE id=?",(f"1390000000{uid}",f"user{uid}@example.org",uid))
        for version,(k,old,new) in enumerate((("identifier",account,f"id{uid}"),
                                            ("mobile",f"1390000000{uid}",f"1380000000{uid}"),
                                            ("email",f"user{uid}@example.org",f"new{uid}@example.org")),1):
            body={k:new,"version":version}
            for wrong in ({},{"current_password":"incorrect"}):
                payload(c.patch(PROFILE,json={**body,**wrong},headers=headers()),422,"USR02")
            payload(c.patch(PROFILE,json=dict(body,current_password=PASSWORD),headers=headers()))
            payload(login(guest(app),old),422,"AUTH02")
            check=guest(app)
            payload(login(check,new))
            with check.session_transaction() as s:
                assert s["user_id"]==uid
    assert scalar(app,"SELECT owner_id FROM activities WHERE id=26")==1
    assert scalar(app,"SELECT count(*) FROM registrations WHERE activity_id=26 AND student_id=4")==1


def test_q019(app):
    load_snapshot(app,"D0")
    c,other=guest(app),guest(app)
    for device in (c,other):
        payload(login(device,"stu01"))
    with c.session_transaction() as s:
        s["csrf_token"]=TOKEN
    assert len(payload(c.get("/api/me/logins"))["events"])==2
    assert payload(post(c,"/api/me/sessions/revoke-others"))["count"]==1
    assert other.get("/api/me/sessions").status_code==401
    new="Cedar-Spring791"
    body=dict(current_password=PASSWORD,new_password=new,confirm_password=new)
    for bad in (dict(current_password="error"),dict(confirm_password="mismatch")):
        payload(post(c,"/api/me/password",dict(body,**bad)),422,"USR02")
    payload(post(c,"/api/me/password",body))
    payload(login(guest(app),"stu01"),422,"AUTH02")
    payload(login(guest(app),"stu01",new))


def test_q020(app):
    load_snapshot(app,"D1")
    for user,account,k,path,other in (("M1","admin01","start","/admin/profile","M2"),
                                      ("S02","stu02","deadline","/me/profile","S03")):
        c=client(app,user=user)
        payload(c.patch("/api/me/preferences",json={k:False},headers=headers()))
        c.post("/logout",data={"csrf_token":TOKEN})
        fresh=guest(app)
        payload(login(fresh,account))
        tag=f'data-pref="{k}"'
        assert "checked" not in page(fresh,path).split(tag)[1].split(">")[0]
        assert "checked" in page(client(app,user=other),path).split(tag)[1].split(">")[0]
    owner=client(app,user="M1")
    message=dict(kind="activity",scope="all",activity_id=26,title="活动变更",body="请核对安排")
    preview=payload(post(owner,NOTICES+"/preview",message))
    sent=payload(post(owner,NOTICES,dict(message,preview_token=preview["preview_token"])),201)
    assert scalar(app,"SELECT count(*) FROM recipients WHERE user_id=4 AND notice_id=?",(sent["notice_id"],))==1


def test_q021(app):
    c=client(app,"D1")
    for path in ("/admin/activities/26","/admin/activities/26?tab=roster",
                 "/api/admin/activities/26/attendance","/admin/students",STUDENTS+"/4"):
        r=c.get(path)
        assert r.status_code==403
        assert "测试学生02" not in r.text and "stu02" not in r.text and "student_no" not in r.text
    for command in ("export-preview","export"):
        r=post(c,"/api/admin/activities/26/"+command,{"type":"roster"})
        payload(r,403,"AUTH03")
        assert "Content-Disposition" not in r.headers and "stu02" not in r.text


def test_q022(app):
    from tests.integration.test_appeal_v3 import submit
    from app.common.v2 import notify
    c=client(app,"D6","S02")
    owner=client(app,user="S01")
    assert "积分明细" in page(c,"/me/points")
    with app.app_context():
        mid=notify(get_db(),"system","独立通知","仅本人可读",[3],"personal")
    path=f"/api/me/messages/{mid}"
    payload(c.get(path),404,"RES01")
    payload(post(c,path+"/read"),404,"RES01")
    assert payload(owner.get(path))["read_at"] is None
    tid=submit(owner,3,scalar(app,"SELECT id FROM credit_ledger WHERE activity_id=26 AND student_id=3"))
    assert payload(owner.get(TICKETS+f"?id={tid}"))["items"][0]["applicant_id"]==3
    assert not payload(c.get(TICKETS+f"?id={tid}"))["items"]
    payload(post(c,TICKETS+f"/{tid}/withdraw",{"version":1}),404,"RES01")
    assert c.get("/me/points?student_id=3").status_code==422
    assert c.get(STUDENTS+"/3?tab=points").status_code==403


def test_q023(app):
    m=client(app,"D1","M1")
    assert guest(app).get("/admin").location=="/login"
    for token in ("","bad"):
        form={**FORM,"title":"伪造活动"}
        if token:
            form["csrf_token"]=token
        assert m.post("/admin/activities",data=form).status_code==403
    assert scalar(app,"SELECT COUNT(*) FROM activities")==1
    assert not scalar(app,"SELECT COUNT(*) FROM activities WHERE title='伪造活动'")


def test_q025(app):
    import re,json
    admin=client(app,"D0","M1")
    add_grant(app,"system")
    parent=None
    ids=[]
    for kind,name in (("college","甲院"),("major","甲专业"),("grade","2025"),("class","一班")):
        d=dict(kind=kind,name=name,parent_id=parent)
        parent=payload(post(admin,UNITS,d))["id"]
        ids.append(parent)
        payload(post(admin,UNITS,d),409,"REV01")
    payload(admin.patch(f"{UNITS}/{ids[0]}",json=dict(parent_id=ids[1],version=1),headers=headers()),422,"USR01")
    assert scalar(app,"SELECT parent_id FROM units WHERE id=?",(ids[0],)) is None
    _,uid=signup(app,profile())
    path=f"{UNITS}/{ids[3]}"
    status=dict(version=1,enabled=False)
    payload(admin.patch(path,json=status,headers=headers()),409,"REV01")
    other=payload(post(admin,UNITS,dict(kind="class",name="二班",parent_id=ids[2])))["id"]
    merged=payload(post(admin,f"{UNITS}/{other}/map",dict(source="一班",version=1)))
    assert merged["count"]==1
    assert not scalar(app,"SELECT enabled FROM units WHERE id=?",(ids[3],))
    assert scalar(app,"SELECT class_name FROM users WHERE id=?",(uid,))=="二班"
    assert scalar(app,"SELECT old_name FROM unit_aliases WHERE unit_id=?",(other,))=="一班"
    rows=json.loads(re.search(r'<script id="units" type="application/json">(.*?)</script>',page(guest(app),"/register"),re.S)[1])
    assert all(r["id"]!=ids[3] for r in rows)
    signup(app,dict(profile(),identifier="other",class_name="二班",mobile="13900000003",email="other@example.org"))


def permission_setup(app):
    reviewer=client(app,"D1","M1")
    applicant=client(app,user="M2")
    add_grant(app,"system")
    with app.app_context():
        get_db().execute("UPDATE users SET college='法学院' WHERE id=4")
    return reviewer,applicant,dict(capability="college",scope="法学院",reason="学院活动组织")


def notice(college="法学院"):
    return dict(kind="college",filters=dict(college=college),title="学院通知",body="请按时参加")


def test_q026(app):
    admin,c,d=permission_setup(app)
    tid=payload(post(c,TICKETS,d))["id"]
    payload(post(c,NOTICES+"/preview",notice()),403,"AUTH03")
    payload(post(admin,f"/api/admin/reviews/{tid}/decision",dict(version=1,action="approve")))
    assert payload(c.get(TICKETS+f"?id={tid}"))["items"][0]["state"]=="approved"
    pre=payload(post(c,NOTICES+"/preview",notice()))
    assert payload(post(c,NOTICES,dict(notice(),preview_token=pre["preview_token"])),201)["count"]==1
    payload(post(c,NOTICES+"/preview",notice("其他学院")),403,"AUTH03")
    assert scalar(app,"SELECT group_concat(capability||scope) FROM grants WHERE user_id=2")=="college法学院"


def test_q027(app):
    admin,c,d=permission_setup(app)
    tid=payload(post(c,TICKETS,d))["id"]
    payload(post(c,TICKETS,d),409,"REV01")
    note="请补充任职信息"
    payload(post(admin,f"/api/admin/reviews/{tid}/decision",dict(version=1,action="supplement",comment=note)))
    items=payload(c.get(TICKETS))["items"]
    assert len(items)==1 and items[0]["comment"]==note and items[0]["state"]=="supplement"
    assert note in page(c,"/me/tickets")
    assert not scalar(app,"SELECT count(*) FROM grants WHERE user_id=2")


def test_q028(app):
    admin,c,_=permission_setup(app)
    with app.app_context():
        get_db().execute("INSERT INTO grants(user_id,capability,valid_from) VALUES(2,'system','2020-01-01')")
    tid=payload(post(c,TICKETS,dict(capability="school",reason="校级活动")))["id"]
    path=f"/api/admin/reviews/{tid}/decision"
    data=dict(version=1,action="approve")
    payload(post(c,path,data),404,"RES01")
    assert not scalar(app,"SELECT count(*) FROM grants WHERE capability='school'")
    payload(post(admin,path,data))
    assert scalar(app,"SELECT granted_by FROM grants WHERE capability='school' AND user_id=2")==1
    assert scalar(app,"SELECT assignee_id FROM tickets WHERE id=?",(tid,))==1


def test_q030(app):
    admin,c,_=permission_setup(app)
    gid=payload(post(admin,"/api/admin/grants",dict(user_id=2,capability="college",scope="法学院")))["id"]
    assert '<option value="college">学院通知</option>' in page(c,"/admin/notices")
    token=payload(post(c,NOTICES+"/preview",notice()))["preview_token"]
    payload(admin.delete(f"/api/admin/grants/{gid}",json={},headers=headers()))
    before=scalar(app,"SELECT count(*) FROM recipients")
    payload(post(c,NOTICES,dict(notice(),preview_token=token)),403,"AUTH03")
    assert scalar(app,"SELECT count(*) FROM recipients")==before
    assert '<option value="college">学院通知</option>' not in page(c,"/admin/notices")


def test_q032(app):
    c=client(app,"D3","M1")
    add_grant(app,"college","甲院")
    with app.app_context():
        db=get_db()
        db.execute("UPDATE users SET college='乙院',mobile='13900000029',email='private@example.org' WHERE id=31")
        db.execute("INSERT INTO activity_scopes(activity_id,college) VALUES(26,'甲院')")
    r=c.get("/api/admin/activities/26/attendance?q=29")
    members=payload(r)["members"]
    assert len(members)==1 and "测试学生29" in r.text
    assert not set(members[0]) & {"mobile","email","password_hash","intro","gender"}
    assert "13900000029" not in r.text and "private@example.org" not in r.text
    payload(c.get(STUDENTS+"/31"),403,"AUTH03")
    payload(post(c,NOTICES+"/preview",notice("乙院")),403,"AUTH03")


def test_q034(app):
    c=accounts(app)
    d=dict(student_no="000007",name="学生",college="甲院",major="甲专业",class_name="一班")
    assert payload(post(c,STUDENTS,d),201)["account"]=="000007"
    payload(post(c,STUDENTS,dict(d,student_no="000008")),201)
    text=page(c,"/admin/students?q=000007&college=甲院&major=甲专业&class_name=一班")
    assert text.count('data-k="学号"')==1 and "000007" in text and "000008" not in text


def workbook(rows):
    book=Workbook()
    book.active.append(TITLES)
    for row in rows:
        book.active.append(row)
    buffer=BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def test_q037(app):
    c=accounts(app)
    row=["0001","张同学","甲院","甲专业","一班"]
    invalid=workbook([row,[],row,["0002",*row[1:-1]]])
    result=upload(c,invalid)
    payload(result,422,"USR04")
    assert [r["row"] for r in result.json["errors"]["rows"]]==[4,5]
    assert scalar(app,"SELECT count(*) FROM users")==34
    good=workbook([row,[],["0002",*row[1:]],["0003",*row[1:]]])
    token=payload(upload(c,good))["preview_token"]
    assert payload(upload(c,good,token),201)["created_count"]==3
    assert scalar(app,"SELECT count(*) FROM users")==37


def test_q038(app):
    c=accounts(app)
    assert payload(upload(c,raw_file(500)))["count"]==500
    for bad in (raw_file(501),raw_file(extra=True),raw_file(formula=True)):
        payload(upload(c,bad),422,"USR04")
    payload(upload(c,raw_file()+bytes(2*1024*1024)),413,"FILE01")
    assert scalar(app,"SELECT count(*) FROM users")==34


def test_q039(app):
    c=accounts(app)
    body=workbook([["0001","甲","甲院","甲专业","一班","2025","first@example.org"],
                   ["0002","乙","甲院","甲专业","一班","2025","a@example.org"]])
    token=payload(upload(c,body))["preview_token"]
    payload(upload(c,raw_file(1),token),409,"REV02")
    signup(app,profile())
    payload(upload(c,body,token),409,"USR03")
    set_clock(app,"24 08:10:00")
    payload(upload(c,body,token),409,"REV02")
    assert scalar(app,"SELECT count(*) FROM users WHERE student_no IN ('0001','0002')")==0
