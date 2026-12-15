"""阶段九现场、结算和申诉。D4、D5 使用 27 人现场和第 28 人人工补签。"""
from io import BytesIO
import sqlite3
from threading import Event
from concurrent.futures import ThreadPoolExecutor

from openpyxl import load_workbook
import pytest

from app.db import get_db
from app.points import service
from tests.conftest import app, load_snapshot, set_clock, add_activity, _participation
from tests.integration.test_recovery import lose_confirmation
from tests.integration.test_v2_transactions import concurrent
from tests.support import CHECK, CODE, SETTLE, VALID, TOKEN, client, payload, post, scalar, rows, page
from credit_checks import fixture, rid, decide, state, PATH, appeal, adjustment, balance


ADMIN = "/api/admin/activities/26"
MANUAL = ADMIN + "/checkins"
KEY = {"X-CSRF-Token":TOKEN, "Idempotency-Key":"repeated-operation"}


def db_exec(app, sql, args=()):
    with app.app_context():
        get_db().execute(sql,args)


def count(app, table="checkins"):
    return scalar(app, f"SELECT count(*) FROM {table}")


def manual(app, uid=30):
    return dict(registration_id=rid(app,uid),reason="现场断网")


def d4(app):
    fixture(app)
    set_clock(app,"26 14:20:00")
    return client(app,user="M1"),client(app,user="S28")


def d5(app):
    owner,student=d4(app)
    set_clock(app,"26 15:00:00")
    payload(post(owner,MANUAL,manual(app)))
    set_clock(app,"27 16:00:00")
    return owner


def supervisor(app, ident, capability):
    uid=100+ident
    db_exec(app,"""INSERT INTO users(id,account,name,role,password_hash)
              SELECT ?,?,?,role,password_hash FROM users WHERE id=1""",(uid,f"admin0{ident}",f"管理{ident}"))
    db_exec(app,"INSERT INTO grants(user_id,capability,valid_from) VALUES(?,?,'2026-01-01')",(uid,capability))
    return client(app,user=f"M{uid}")


def makeup(app,uid=30):
    return dict(kind="makeup",**manual(app,uid))


def xlsx(c,path,args):
    token=payload(post(c,path+"-preview",args))["preview_token"]
    response=post(c,path,dict(args,preview_token=token))
    assert response.status_code==200
    return list(load_workbook(BytesIO(response.data)).active.values)


def test_q081(app):
    _,student=d4(app)
    set_clock(app,"26 14:29:59")
    first=payload(student.post(CHECK,json=VALID,headers=KEY),201)
    set_clock(app,"26 14:30:01")
    replay=payload(student.post(CHECK,json=VALID,headers=KEY))
    assert replay["checked_at"]==first["checked_at"]=="2026-12-26 14:29:59"
    assert replay["replayed"] and count(app)==28


def test_q083(app):
    visitor=client(app,"D3","S31")
    payload(post(visitor,CHECK,VALID),409,"CHK01")
    assert not scalar(app,"SELECT count(*) FROM registrations WHERE student_id=33")
    payload(post(client(app,user="M1"),MANUAL,dict(registration_id=999999,reason="申请核实")),409,"CHK06")
    assert count(app)==0


def test_q084(app):
    owner,student=d4(app)
    args=manual(app)
    payload(post(owner,MANUAL,dict(args,reason=" ")),422,"CHK07")
    payload(post(owner,MANUAL,args))
    assert tuple(rows(app,"SELECT operator_id,checked_at,reason FROM checkins WHERE method='manual'")[0])==(
        1,"2026-12-26 14:20:00","现场断网")
    assert scalar(app,"SELECT count(*) FROM recipients WHERE user_id=30")==1
    assert "补签成功" in page(student,"/me/messages")


def test_q085(app):
    owner,student=d4(app)
    args=manual(app)
    a,b=concurrent(lambda:post(student,CHECK,VALID),lambda:post(owner,MANUAL,args))
    assert a.status_code in (200,201)
    first,second=a.json["data"],payload(b)
    set_clock(app,"26 14:25:00")
    later=payload(post(owner,MANUAL,args))
    for key in ("method","checked_at"):
        assert first[key]==second[key]==later[key]
    assert first["checked_at"]=="2026-12-26 14:20:00"
    assert count(app)==28 and scalar(app,"SELECT count(*) FROM recipients WHERE user_id=30")==1


def test_q086(app):
    owner=d5(app)
    set_clock(app,"27 16:01:00")
    args=manual(app,31)
    a=payload(post(owner,MANUAL,args))
    b=payload(post(owner,MANUAL,args))
    assert a["checked_at"]==b["checked_at"]=="2026-12-27 16:01:00" and count(app)==29
    fixture(app,True)
    payload(post(client(app,user="M1"),MANUAL,manual(app,31)),409,"CHK06")
    assert count(app)==28


def test_q087(app):
    owner,_=d4(app)
    db_exec(app,"UPDATE users SET mobile='13812345678', email='u01@example.org' WHERE id=3")
    for group,total in (("absent",3),("active",30)):
        data=xlsx(owner,ADMIN+"/export",dict(type="roster",state=group))
        assert len(data)==total+1
        for private in ("签到码","补签原因","联系方式","021486","13812345678","u01@example.org","现场断网"):
            assert private not in str(data)
    assert scalar(app,"SELECT count(*) FROM audit_logs WHERE action='export' AND actor_id=1")==2


def test_q089(app):
    _,student=d4(app)
    set_clock(app,"26 14:29:59")
    payload(post(student,PATH,makeup(app)),409,"CHK06")
    set_clock(app,"26 14:30:00")
    tid=payload(post(student,PATH,makeup(app)))["ticket_id"]
    assert count(app,"tickets")==1 and state(app,tid)=="pending" and count(app)==27


@pytest.mark.parametrize("stamp",["27 15:59:59","27 16:00:00"])
def test_q090(app,stamp):
    _,student=d4(app)
    set_clock(app,stamp)
    before=stamp.endswith("59")
    payload(post(student,PATH,makeup(app)),200 if before else 409,"OK" if before else "CHK06")
    assert count(app,"tickets")==int(before)


def test_q092(app):
    _,student=d4(app)
    set_clock(app,"26 14:30:00")
    payload(post(student,PATH,dict(makeup(app),reason=" ")),422,"CHK07")
    tid=payload(post(student,PATH,makeup(app)))["ticket_id"]
    payload(post(student,PATH,makeup(app)),409,"TKT01")
    assert count(app,"tickets")==1 and state(app,tid)=="pending"


def test_q093(app):
    _,student=d4(app)
    set_clock(app,"26 14:30:00")
    tid=payload(post(student,PATH,makeup(app)))["ticket_id"]
    payload(decide(app,tid,"approve","已核实现场记录"))
    assert "已通过" in page(student,"/me/tickets") and "已核实现场记录" in page(student,"/me/messages")
    assert count(app)==28 and scalar(app,"SELECT method FROM checkins WHERE ticket_id=?",(tid,))=="manual"


def test_q095(app):
    owner,_=d4(app)
    set_clock(app,"26 14:30:00")
    tid=payload(post(client(app,user="S29"),PATH,makeup(app,31)))["ticket_id"]
    set_clock(app,"27 16:00:00")
    payload(post(owner,SETTLE,{}),409,"SET04")
    assert count(app,"point_records")==0
    payload(decide(app,tid,"approve","核实"))
    assert payload(owner.get(SETTLE))["count"]==28


def test_q098(app):
    owner=client(app,"D1","M1")
    args=manual(app,4)
    set_clock(app,"26 13:59:59")
    payload(post(owner,MANUAL,args),409,"CHK06")
    set_clock(app,"26 14:00:00")
    payload(post(owner,MANUAL,args))
    assert tuple(rows(app,"SELECT registration_id,operator_id,checked_at FROM checkins")[0])==(
        args["registration_id"],1,"2026-12-26 14:00:00")


def test_q101(app):
    owner,_=d4(app)
    for stamp,code in (("26 14:20:00","SET02"),("26 16:00:00","SET04"),("27 15:59:59","SET04")):
        set_clock(app,stamp)
        payload(post(owner,SETTLE,{}),409,code)
        assert count(app,"point_records")==count(app,"settlements")==0


def test_q104(app):
    owner=d5(app)
    token=payload(owner.get(SETTLE))["preview_token"]
    payload(post(client(app,user="M1"),MANUAL,manual(app,31)))
    payload(post(owner,SETTLE,dict(preview_token=token)),409,"REV02")
    assert count(app,"point_records")==0
    data=payload(owner.get(SETTLE))
    assert (data["count"],data["total"])==(29,58)


def test_q105(app,monkeypatch):
    owner=d5(app)
    other=client(app,user="M1")
    args=manual(app,31)
    started,waiting=Event(),Event()
    original=service.repository.credit
    def credit(*args):
        started.set()
        assert waiting.wait(5)
        original(*args)
    monkeypatch.setattr(service.repository,"credit",credit)
    def manual_request():
        assert started.wait(5)
        waiting.set()
        return post(other,MANUAL,args)
    with ThreadPoolExecutor(2) as pool:
        job=pool.submit(manual_request)
        assert payload(post(owner,SETTLE))["count"]==28
        payload(job.result(),409,"CHK06")
    assert count(app,"point_records")==28 and not scalar(app,"SELECT count(*) FROM credit_ledger WHERE student_id=31")


@pytest.mark.parametrize("failure",["credit","notify"])
def test_q106(app,monkeypatch,failure):
    owner=d5(app)
    module=service.repository if failure=="credit" else service.v2
    original=getattr(module,failure)
    positions=[]
    def inject(*args,**kwargs):
        positions.append(1)
        if len(positions)==(14 if failure=="credit" else 28):
            raise sqlite3.OperationalError("模拟写入中断")
        return original(*args,**kwargs)
    monkeypatch.setattr(module,failure,inject)
    payload(post(owner,SETTLE),503,"SET03")
    assert len(positions)==(14 if failure=="credit" else 28)
    assert count(app,"point_records")==count(app,"settlements")==0
    assert not scalar(app,"SELECT count(*) FROM notifications WHERE event_key LIKE 'credit:%'")
    assert scalar(app,"SELECT status FROM activities")=="published"


def test_q107(app,monkeypatch):
    owner=d5(app)
    data=dict(preview_token=payload(owner.get(SETTLE))["preview_token"])
    with monkeypatch.context() as patch:
        lose_confirmation(patch,service)
        payload(owner.post(SETTLE,json=data,headers=KEY),503,"SYS02")
    receipt=payload(owner.get(SETTLE))
    assert receipt["status"]=="settled" and receipt["total"]==56
    again=payload(owner.post(SETTLE,json=data,headers=KEY))
    assert again["replayed"] and again["settled_at"]==receipt["settled_at"]
    assert count(app,"point_records")==28 and count(app,"settlements")==1


def test_q108(app):
    import re
    from tests.integration.test_account_boundaries import status
    from tests.conftest import PASSWORD
    owner=d5(app)
    manager=supervisor(app,4,"school")
    db_exec(app,"INSERT INTO admin_grants VALUES(104,'student_manage','2026-12-01 00:00:00')")
    disabled=status(manager,30,False,1)
    assert payload(post(owner,SETTLE))["total"]==56
    booked=xlsx(owner,"/api/admin/settlements/export",dict(activity_id=26,from_date="2026-12-27",to_date="2026-12-27"))[1:]
    assert len(booked)==28 and sum(r[4] for r in booked)==56
    status(manager,30,True,disabled["version"])
    c=app.test_client()
    token=re.search('name="csrf_token" value="([^"]+)',c.get('/login').text)[1]
    assert c.post("/login",data=dict(account="stu28",password=PASSWORD,csrf_token=token)).status_code==303
    assert 'data-testid="points-total">2<' in page(c,"/me/points")


def historical(app,stamp):
    fixture(app,True)
    with app.app_context():
        db=get_db()
        add_activity(db,25)
        _participation(db,25,[1],1,True)
        db.execute("""UPDATE activities SET settled_at=:stamp,
                    reg_start=datetime(:stamp,'-3 days'), reg_end=datetime(:stamp,'-2 days'),
                    start_at=datetime(:stamp,'-27 hours'),end_at=datetime(:stamp,'-25 hours'),
                    checkin_start=datetime(:stamp,'-27 hours'),checkin_end=datetime(:stamp,'-26 hours')
                    WHERE id=25""",dict(stamp=stamp))
        db.execute("UPDATE registrations SET registered_at=datetime(?,'-52 hours') WHERE activity_id=25",(stamp,))
        db.execute("""UPDATE checkins SET checked_at=datetime(?,'-27 hours') WHERE registration_id
                      IN (SELECT id FROM registrations WHERE activity_id=25)""",(stamp,))
        db.execute("UPDATE point_records SET credited_at=? WHERE settlement_id IS NULL",(stamp,))


def test_q109(app):
    historical(app,"2026-08-31 16:05:00")
    text=page(client(app),"/me/points?from_date=2026-08-31&to_date=2026-08-31")
    assert 'data-testid="points-total">7<' in text
    assert '本学期净额</small></a><div class="num">2<' in text
    assert '获分活动数</small><div class="num">2<' in text
    assert 'data-activity-id="25"' in text and 'data-activity-id="26"' not in text and "+5 分" in text


@pytest.mark.parametrize("stamp",["16:04:59","16:05:00"])
def test_q110(app,stamp):
    body=appeal(app)
    app.config["CLOCK"]=lambda:"2027-01-03 "+stamp
    before=stamp.endswith("59")
    payload(post(client(app),PATH,body),200 if before else 409,"OK" if before else "TKT01")
    assert count(app,"tickets")==int(before)


def test_q114(app):
    fixture(app,True)
    student=client(app,user="S29")
    assert "积分申诉" in page(student,"/me/registrations")
    tid=payload(post(student,PATH,dict(makeup(app,31),kind="appeal")))["ticket_id"]
    owner=client(app,user="M1")
    url=f"/api/admin/reviews/{tid}"
    args=dict(target=2,comment="签到册核实到场")
    token=payload(post(owner,url+"/adjustment-preview",args))["preview_token"]
    for _ in range(2):
        payload(owner.post(url+"/decision",json=dict(args,version=1,action="approve",preview_token=token),headers=KEY))
    assert count(app)==28 and scalar(app,"SELECT comment FROM tickets WHERE id=?",(tid,))==args["comment"]
    assert scalar(app,"SELECT sum(amount) FROM credit_ledger WHERE student_id=31")==2
    assert count(app,"point_records")==29


def test_q115(app):
    tid,owner,url,data=adjustment(app)
    for _ in range(2):
        payload(owner.post(url+"/decision",json=data,headers=KEY))
    assert [tuple(r) for r in rows(app,"SELECT kind,amount FROM credit_ledger WHERE student_id=3 ORDER BY id")]==[
        ("original",2),("adjustment",-1)]
    assert balance(app)==1


def test_q120(app):
    tid,owner,url,data=adjustment(app,0)
    payload(post(owner,url+"/decision",data))
    receipt=payload(owner.get(SETTLE))
    assert (receipt["count"],receipt["total"])==(28,56)
    assert "净额 54 分" in page(owner,"/admin/settlements?status=settled")
    assert balance(app)==0 and '获分活动数</small><div class="num">0<' in page(client(app),"/me/points")
