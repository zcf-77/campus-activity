import pytest
from app.db import get_db
from app.inbox.reminders import scan
from tests.conftest import app, load_snapshot, set_clock
from tests.support import client, page, payload, post, scalar, rows, SETTLE

PATH = "/api/me/participation-tickets"


def rid(app, uid):
    return scalar(app, "SELECT id FROM registrations WHERE activity_id=26 AND student_id=?", (uid,))


def fixture(app, settled=False):
    load_snapshot(app, "D5" if settled else "D4")
    with app.app_context():
        db = get_db()
        if settled:
            db.execute("""UPDATE checkins SET method='manual',operator_id=1,reason='现场核实',
                        checked_at='2026-12-26 15:00:00' WHERE registration_id=?""", (rid(app, 30),))
        else:
            db.execute("DELETE FROM checkins WHERE registration_id=?", (rid(app, 30),))
    if settled:
        set_clock(app, "27 16:05:00")
        result = payload(post(client(app, user="M1"), SETTLE))
        assert result["count"] == 28 and result["total"] == 56
        assert result["manual"] == 1
    else:
        set_clock(app, "26 14:30:00")
        assert scalar(app, "SELECT count(*) FROM checkins") == 27


def ticket(app, stamp="26 14:30:00"):
    fixture(app)
    set_clock(app, stamp)
    c = client(app, user="S28")
    body = dict(kind="makeup", reason="签到时断网", registration_id=rid(app, 30))
    return payload(post(c, PATH, body))["ticket_id"]


def decide(app, tid, action, comment, version=1, user="M1"):
    return post(client(app, user=user), f"/api/admin/reviews/{tid}/decision",
                dict(action=action, version=version, comment=comment))


def state(app, tid):
    return scalar(app, "SELECT state FROM tickets WHERE id=?", (tid,))


def test_q091(app):
    fixture(app)
    set_clock(app,"26 14:31:00")
    body = dict(kind="makeup", registration_id=rid(app, 3), reason="申请核实")
    payload(post(client(app), PATH, body), 409, "CHK06")
    assert not scalar(app, "SELECT count(*) FROM registrations WHERE student_id=33")
    payload(post(client(app, user="S31"), PATH, dict(body,registration_id=rid(app,30))), 404, "RES01")
    assert scalar(app, "SELECT count(*) FROM tickets") == 0


def test_q094(app):
    tid = ticket(app)
    payload(decide(app,tid,"reject"," "),400,"REQ01")
    assert state(app,tid) == "pending"
    payload(decide(app,tid,"reject","未找到入场记录"))
    assert state(app,tid) == "rejected"
    assert "未找到入场记录" in page(client(app,user="S28"),"/me/tickets")
    assert scalar(app,"SELECT count(*) FROM checkins") == 27


def test_q096(app):
    tid = ticket(app)
    payload(decide(app,tid,"approve","核实",user="M2"),404,"RES01")
    assert state(app,tid) == "pending"
    assert scalar(app,"SELECT count(*) FROM checkins") == 27
    assert scalar(app,"SELECT count(*) FROM ticket_events") == 1


def appeal(app, uid=3):
    fixture(app, True)
    return dict(kind="appeal", registration_id=rid(app,uid), reason="申请复核",
                record_id=scalar(app,"SELECT id FROM credit_ledger WHERE student_id=3"))


def balance(app):
    return scalar(app,"SELECT sum(amount) FROM credit_ledger WHERE student_id=3")


def test_q111(app):
    body = appeal(app)
    c = client(app)
    payload(post(c,PATH,dict(body,reason=" ")),400,"REQ01")
    payload(post(c,PATH,body))
    payload(post(c,PATH,body),409,"TKT01")
    assert scalar(app,"SELECT count(*) FROM tickets WHERE state='pending'") == 1
    assert balance(app) == 2


def test_q112(app):
    body = appeal(app,31)
    payload(post(client(app,user="S29"), PATH, body),404,"RES01")
    assert scalar(app,"SELECT count(*) FROM tickets") == 0
    assert scalar(app,"SELECT count(*) FROM credit_ledger WHERE student_id=3") == 1
    assert balance(app) == 2


def test_q113(app):
    body = appeal(app)
    before = tuple(rows(app,"SELECT * FROM point_records WHERE id=?",(body["record_id"],))[0])
    c = client(app)
    tid = payload(post(c,PATH,body))["ticket_id"]
    payload(decide(app,tid,"reject","已按标准足额发放"))
    assert state(app,tid) == "rejected"
    assert "已按标准足额发放" in page(c,"/me/tickets")
    assert tuple(rows(app,"SELECT * FROM point_records WHERE id=?",(body["record_id"],))[0]) == before
    assert balance(app) == 2


@pytest.mark.parametrize("supplement",[False,True])
def test_q152(app,supplement):
    tid = ticket(app)
    if supplement:
        payload(decide(app,tid,"supplement","请补充证明"))
    ver = 2 if supplement else 1
    payload(post(client(app,user="S28"),f"/api/me/tickets/{tid}/withdraw",dict(version=ver)))
    payload(decide(app,tid,"approve","旧审核页",version=ver),409,"REV01")
    assert state(app,tid) == "withdrawn"
    assert scalar(app,"SELECT count(*) FROM tickets WHERE state IN ('pending','supplement')") == 0
    assert scalar(app,"SELECT count(*) FROM checkins") == 27


def test_q153(app):
    tid = ticket(app,"27 15:59:00")
    set_clock(app,"27 16:01:00")
    payload(decide(app,tid,"supplement","补充证明"))
    set_clock(app,"27 16:20:00")
    payload(post(client(app,user="S28"),f"/api/me/tickets/{tid}/supplement",
                 dict(version=2,reason="现场有签到表")))
    payload(decide(app,tid,"approve","已核实签到表",version=3))
    info = payload(client(app,user="S28").get("/api/me/tickets"))["items"][0]
    assert info["state"] == "approved"
    assert "签到时断网" in info["reason"] and "现场有签到表" in info["reason"]
    assert [e["action"] for e in info["events"]] == ["submit","supplement","provide","approve"]
    assert scalar(app,"SELECT count(*) FROM checkins WHERE ticket_id=?",(tid,)) == 1


def test_q154(app):
    tid = ticket(app)
    set_clock(app,"26 15:00:00")
    payload(decide(app,tid,"supplement","需要补充"))
    set_clock(app,"27 15:01:00")
    with app.app_context():
        scan()
    assert state(app,tid) == "expired"
    assert scalar(app,"""SELECT count(*) FROM notifications n JOIN recipients r ON r.notice_id=n.id
                         WHERE n.event_key=? AND r.user_id=30""",(f"ticket:{tid}:2",)) == 1
    set_clock(app,"27 16:00:00")
    assert payload(client(app,user="M1").get(SETTLE))["count"] == 27


def test_q155(app):
    tid = ticket(app)
    with app.app_context():
        get_db().execute("INSERT INTO grants(user_id,capability,valid_from) VALUES(2,'system','2026-01-01')")
    from credit_full_checks import supervisor
    school = supervisor(app,4,"school")
    for day,expected in [(27,[1]),(28,[1,104])]:
        set_clock(app,f"{day} 14:30:00")
        with app.app_context():
            scan()
            scan()
        recipients = rows(app,"""SELECT r.user_id FROM notifications n JOIN recipients r ON r.notice_id=n.id
                                  WHERE n.event_key LIKE ? ORDER BY n.event_key""",(f"ticket:alert:{tid}:%",))
        assert [r[0] for r in recipients] == expected
        assert state(app,tid) == "pending"
        assert scalar(app,"SELECT count(*) FROM checkins") == 27


    system = client(app,user="M2")
    assert payload(system.get("/api/admin/reviews"))["items"] == []
    payload(post(system,f"/api/admin/reviews/{tid}/claim",dict(version=1)),404,"RES01")
    payload(decide(app,tid,"approve","无权审批",user="M2"),404,"RES01")
    assert payload(school.get("/api/admin/reviews"))["items"][0]["id"] == tid


def test_q088(app):
    from tests.support import REG, CHECK, VALID
    from tests.conftest import add_activity
    c = client(app,"D0")
    with app.app_context():
        add_activity(get_db())
        get_db().execute("UPDATE activities SET checkin_start='2026-12-26 14:10:00' WHERE id=26")
    set_clock(app,"26 10:00:00")
    payload(post(c,REG),201)
    set_clock(app,"26 14:00:00")
    payload(post(c,CHECK,VALID),409,"CHK02")
    result = payload(post(client(app,user="M1"),"/api/admin/activities/26/checkins",
                          dict(registration_id=rid(app,3),reason="开场到场核实")))
    assert result["method"]=="manual" and result["checked_at"]=="2026-12-26 14:00:00"


def test_q097(app):
    from tests.integration.test_v2_transactions import concurrent
    tid = ticket(app)
    a,b = client(app,user="M1"),client(app,user="M1")
    manual = dict(registration_id=rid(app,30),reason="现场核实")
    review = dict(action="approve",version=1,comment="现场核实")
    first,other = concurrent(lambda:post(a,f"/api/admin/reviews/{tid}/decision",review),
                             lambda:post(b,"/api/admin/activities/26/checkins",manual))
    assert first.status_code in (200,409)
    payload(other)
    assert state(app,tid)=="approved"
    assert scalar(app,"SELECT count(*) FROM checkins WHERE ticket_id=?",(tid,))==1
    assert scalar(app,"SELECT count(*) FROM checkins")==28
    set_clock(app,"27 16:00:00")
    assert payload(post(a,SETTLE))["total"]==56
    assert scalar(app,"SELECT count(*) FROM credit_ledger WHERE student_id=30")==1


def adjustment(app,target=1):
    body = appeal(app)
    tid = payload(post(client(app),PATH,body))["ticket_id"]
    admin = client(app,user="M1")
    url = f"/api/admin/reviews/{tid}"
    params = dict(target=target,comment="现场登记复核")
    token = payload(post(admin,url+"/adjustment-preview",params))["preview_token"]
    return tid,admin,url,dict(params,version=1,action="approve",preview_token=token)


def test_q117(app):
    tid,admin,url,data = adjustment(app,2)
    for target in (-1,3):
        payload(post(admin,url+"/adjustment-preview",dict(target=target,comment=data["comment"])),400,"REQ01")
    payload(post(admin,url+"/decision",data))
    assert state(app,tid)=="approved" and balance(app)==2
    assert scalar(app,"SELECT count(*) FROM point_records WHERE kind='adjustment'")==0


def test_q118(app):
    from tests.support import race
    tid,admin,url,data = adjustment(app)
    a,b = race(app,["M1","M1"],url+"/decision",data)
    payload(a)
    payload(b,409,"REV01")
    assert state(app,tid)=="approved" and balance(app)==1
    assert scalar(app,"SELECT count(*) FROM point_records WHERE ticket_id=?",(tid,))==1
    assert scalar(app,"SELECT count(*) FROM ticket_events WHERE ticket_id=? AND action='approve'",(tid,))==1
    assert scalar(app,"""SELECT count(*) FROM notifications n JOIN recipients r ON r.notice_id=n.id
                         WHERE n.event_key=? AND r.user_id=3""",(f"ticket:{tid}:1",)) == 1


def test_q119(app):
    tid,admin,url,data = adjustment(app)
    with app.app_context():
        get_db().execute("""CREATE TRIGGER fail_adjustment BEFORE INSERT ON point_records
                            WHEN NEW.kind='adjustment' BEGIN SELECT RAISE(ABORT,'fault'); END""")
    payload(post(admin,url+"/decision",data),500,"SYS03")
    assert state(app,tid)=="pending" and balance(app)==2
    assert scalar(app,"SELECT count(*) FROM point_records WHERE ticket_id=?",(tid,))==0
    with app.app_context():
        get_db().execute("DROP TRIGGER fail_adjustment")
    payload(post(admin,url+"/decision",data))
    assert state(app,tid)=="approved" and balance(app)==1
    assert scalar(app,"SELECT count(*) FROM point_records WHERE ticket_id=?",(tid,))==1


def test_q116(app):
    tid,admin,url,data = adjustment(app)
    student=client(app)
    payload(post(student,url+"/decision",data),404,"RES01")
    payload(post(admin,url+"/decision",dict(data,preview_token="")),409,"REV02")
    original=tuple(rows(app,"SELECT * FROM credit_ledger WHERE student_id=3")[0])
    number=scalar(app,"SELECT id FROM credit_ledger WHERE student_id=3")
    assert admin.patch(f"/api/admin/point-records/{number}",json={"amount":1}).status_code in (404,405)
    payload(post(admin,SETTLE,dict(amount=1,record_id=number)),400,"REQ01")
    assert tuple(rows(app,"SELECT * FROM credit_ledger WHERE student_id=3")[0])==original
    assert admin.post("/api/admin/adjustments",json=data).status_code in (404,405)
    assert state(app,tid)=="pending" and balance(app)==2
    with app.app_context():
        get_db().execute("UPDATE tickets SET applicant_id=1 WHERE id=?",(tid,))
    payload(post(admin,url+"/decision",data),404,"RES01")
    assert scalar(app,"SELECT count(*) FROM point_records WHERE kind='adjustment'")==0
