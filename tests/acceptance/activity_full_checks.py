"""阶段九活动、报名及候补验收。所有写入限定到 pytest 单用例临时库。"""
import json
from uuid import uuid4

import pytest

from app.db import transaction
from app.registrations.queue import scan
from tests.acceptance.activity_checks import (
    API, NEW, ACTIVE, cancel_request, lineup, preview, withdraw,
)
from tests.conftest import load_snapshot, set_clock
from tests.integration.test_notices_v2 import send, DATA, ROOT
from tests.integration.test_queue_race import parallel
from tests.integration.test_queue_v3 import LIST, PREVIEW, quit_one
from tests.support import (
    ADMIN, CHECK, FORM, REG, SETTLE, TOKEN, VALID, client, form, page, post, payload, scalar,
)


def request_key(c, path, body, key):
    return c.post(path, json=body, headers={"X-CSRF-Token":TOKEN,"Idempotency-Key":key})


def test_Q042(app):
    m = client(app, "D0", "M1")
    values = dict(title="志愿服务",action="save")
    assert form(m, values).status_code == 303
    aid = scalar(app,"SELECT id FROM activities WHERE status='draft'")
    for field, value in (("capacity","0"),("points","-1")):
        assert form(m, dict(values, **{field:value})).status_code == 422
    data = dict(FORM, version=1, organizer="团委", category="志愿服务")
    token = payload(post(m, NEW,dict(data, activity_id=aid)))["preview_token"]
    result = m.delete(f"/api/admin/activities/{aid}", json={"version":1},
                      headers={"X-CSRF-Token":TOKEN,"Idempotency-Key":uuid4().hex})
    assert payload(result)["deleted"]
    assert m.post(f"{ADMIN}/{aid}",data=dict(data,csrf_token=TOKEN,
                  request_key=uuid4().hex, preview_token=token)).status_code==404
    assert scalar(app, "SELECT COUNT(*) FROM activities")==0


def test_Q046(app):
    m = client(app,"D0","M1")
    data = dict(FORM,organizer="校团委",category="志愿服务",reg_end=FORM["start_at"])
    assert post(m, NEW, dict(data,reg_end="2026-12-26T14:01")).json["code"]=="ACT05"
    assert post(m, NEW, dict(data,checkin_end=FORM["checkin_start"])).json["code"]=="ACT04"
    assert form(m,data).status_code==303
    assert scalar(app, "SELECT COUNT(*) FROM activities WHERE status='published' AND reg_end=start_at")==1


def test_Q053(app):
    m = client(app,"D1","M1")
    assert post(m,API+"/cancel-preview",dict(version=1,reason=" ")).json["code"]=="ACT12"
    data = dict(version=1,reason="场地关闭")
    data["preview_token"] = payload(post(m,API+"/cancel-preview",data))["preview_token"]
    for _ in range(2):
        assert payload(request_key(m,API+"/cancel",data,"cancel"))["count"]==18
    s = client(app,user="S02")
    assert FORM["title"] not in page(s,"/activities")
    assert FORM["title"] in page(s,"/me/registrations?status=cancelled")
    assert "场地关闭" in page(s,"/activities/26")
    assert scalar(app, "SELECT COUNT(DISTINCT user_id) FROM recipients")==18
    assert scalar(app, "SELECT COUNT(*) FROM recipients")==18


def test_Q054(app):
    m = client(app,"D1","M1")
    payload(post(m,API+"/cancel",cancel_request(m)))
    set_clock(app,"26 14:08:00")
    s = client(app,user="S02")
    rid = scalar(app,"SELECT id FROM registrations WHERE student_id=4")
    assert post(s,CHECK,VALID).status_code==409
    assert post(m,API+"/checkins",dict(registration_id=rid,reason="核实")).status_code==409
    set_clock(app,"27 16:00:00")
    assert post(m,SETTLE).status_code==409
    assert scalar(app,ACTIVE)==18 and scalar(app,"SELECT COUNT(*) FROM checkins")==0
    assert scalar(app,"SELECT COUNT(*) FROM credit_ledger")==0
    assert FORM["title"] not in page(m,"/admin/settlements")


def test_Q055(app):
    m = client(app,"D3","M1")
    assert preview(m,location="更换场地").json["code"]=="ACT07"
    assert post(m,API+"/cancel-preview",dict(version=1,reason="改场地")).json["code"]=="ACT11"
    data = dict(DATA,body="请从北门入场")
    token = payload(send(m,data,ROOT+"/preview"))["preview_token"]
    payload(send(m,dict(data,preview_token=token)),201)
    assert scalar(app,"SELECT COUNT(*) FROM recipients")==30
    assert "请从北门入场" in page(client(app),"/activities/26")


def test_Q056(app):
    m = client(app,"D0","M1")
    assert form(m,dict(title=FORM["title"],action="save")).status_code==303
    aid = scalar(app,"SELECT id FROM activities")
    mode = json.dumps(dict(immediate=True,lead_minutes=120,offset_minutes=0,duration_minutes=30))
    data = dict(FORM,version=1,start_at="2026-12-24T08:05",end_at="2026-12-24T09:05",
                category="志愿服务",organizer="团委",schedule_mode=mode)
    token = payload(post(m,NEW,dict(data,activity_id=aid)))["preview_token"]
    def publish():
        return m.post(f"{ADMIN}/{aid}", data=dict(data, csrf_token=TOKEN,request_key="publish",preview_token=token))
    set_clock(app,"24 08:05:00")
    assert publish().status_code in (409,422)
    assert scalar(app,"SELECT status FROM activities")=="draft"
    data["start_at"]="2026-12-24T08:30"
    token = payload(post(m,NEW,dict(data,activity_id=aid)))["preview_token"]
    assert publish().status_code==303
    code = scalar(app,"SELECT checkin_code FROM activities")
    assert publish().status_code==303
    assert len(code)==6 and scalar(app,"SELECT checkin_code FROM activities")==code
    assert scalar(app,"SELECT COUNT(*) FROM activities")==1


def test_Q058(app):
    m = client(app,"D0","M1")
    with app.app_context(), transaction() as db:
        db.execute("UPDATE users SET college='甲院' WHERE id=3")
        db.execute("UPDATE users SET college='乙院' WHERE id=32")
    assert form(m,dict(FORM,scopes=json.dumps([{"college":"甲院"}]))).status_code==303
    aid = scalar(app,"SELECT id FROM activities")
    set_clock(app,"26 10:00:00")
    a,b=client(app),client(app,user="S30")
    base=f"/api/activities/{aid}/"
    token=payload(post(a,base+"registration-preview"))["preview_token"]
    assert payload(post(a,base+"registrations",{"preview_token":token}),201)["registration_id"]
    assert "范围不符" in page(b,f"/activities/{aid}")
    payload(post(b,base+"registrations",{"preview_token":token}),403,"AUTH03")
    assert scalar(app,"SELECT COUNT(*) FROM registrations WHERE student_id=32")==0


def test_Q059(app):
    m = client(app,"D1","M1")
    with app.app_context(), transaction() as db:
        db.execute("""INSERT INTO users(id,account,name,role,password_hash)
                     SELECT 35,'admin03','测试管理员03','admin',password_hash FROM users WHERE id=1""")
    other = client(app,user="M35")
    tid=payload(post(m,API+"/transfers",dict(receiver_id=35,reason="轮岗")))["transfer_id"]
    payload(post(other,f"/api/admin/transfers/{tid}/decision",dict(action="accept")))
    roster=ADMIN+"/26?tab=roster"
    assert m.get(roster).status_code==404 and "测试学生" in page(other,roster)
    assert preview(m,location="南楼").status_code==404
    assert payload(preview(other,version=2,location="南楼"))["affected_count"]==18
    assert "已接手" in page(other,ADMIN+"/26?tab=logs")
    assert scalar(app,ACTIVE)==18


def test_Q061(app):
    c=client(app,"D1")
    body=dict(preview_token=payload(post(c,PREVIEW))["preview_token"])
    receipt=payload(request_key(c,REG,body,"join"),201)
    replay=payload(request_key(c,REG,body,"join"))
    assert replay["registration_id"]==receipt["registration_id"]
    assert "11 / 30" in page(c,"/activities/26")
    assert payload(post(client(app),REG))["registration_id"]==receipt["registration_id"]
    assert scalar(app, ACTIVE)==19
    assert scalar(app,"SELECT COUNT(*) FROM notifications WHERE event_key LIKE 'registered:%'")==1


def test_Q062(app):
    a,b=client(app,"D2","S30"),client(app,user="S31")
    with app.app_context(), transaction() as db:
        db.execute("UPDATE activities SET wait_enabled=1")
    responses=parallel([lambda: post(a,REG),lambda: post(b,REG)])
    assert sorted(r.status_code for r in responses)==[201,409]
    loser=next(person for person,result in zip((a,b),responses) if result.status_code==409)
    assert "加入候补" in page(loser,"/activities/26")
    assert scalar(app,ACTIVE)==30 and scalar(app,"SELECT COUNT(*) FROM waitlist")==0


def test_Q064(app):
    c=client(app,"D1")
    first=payload(post(c,REG),201)["registration_id"]
    url=f"{REG}/{first}/withdraw"
    payload(request_key(c,url,{},"old"))
    second=payload(post(c,REG),201)["registration_id"]
    replay=payload(request_key(c,url,{},"old"))
    assert replay["withdrawn_at"] and not replay["can_register"]
    assert scalar(app,ACTIVE+" AND id=?",(second,))==1
    assert scalar(app,"SELECT COUNT(*) FROM registrations WHERE withdrawn_at IS NOT NULL AND id=?",(first,))==1
    assert scalar(app,"SELECT COUNT(*) FROM recipients WHERE user_id=3")==3


@pytest.mark.parametrize("at,allowed",[("11:59:59",True),("12:00:00",False)])
def test_Q065(app,at,allowed):
    c=client(app,"D2","S30")
    set_clock(app,"26 "+at)
    assert withdraw(app,2).status_code==(200 if allowed else 409)
    assert post(c,REG).status_code==(201 if allowed else 409)
    assert scalar(app,ACTIVE+" AND student_id=32")==int(allowed)


def conflict_fixture(app):
    load_snapshot(app,"L")
    with app.app_context(), transaction() as db:
        db.execute("UPDATE registrations SET student_id=34 WHERE student_id=3 AND activity_id=27")
    c=client(app)
    payload(post(c,REG),201)
    return c


def test_Q066(app):
    c=conflict_fixture(app)
    url="/api/activities/28/"
    state=payload(post(c,url+"registration-preview"))
    assert [x["id"] for x in state["conflicts"]]==[26]
    assert scalar(app,"SELECT COUNT(*) FROM registrations WHERE activity_id=28")==0
    payload(post(c,url+"registrations",dict(preview_token=state["preview_token"],confirmed=True)),201)
    assert scalar(app,"SELECT COUNT(*) FROM registrations WHERE student_id=3 AND activity_id IN (26,28) AND withdrawn_at IS NULL")==2
    with app.app_context(),transaction() as db:
        db.execute("""UPDATE activities SET start_at='2026-12-26 16:00:00',end_at='2026-12-26 18:00:00',
                      checkin_start='2026-12-26 16:00:00',checkin_end='2026-12-26 16:30:00',capacity=31 WHERE id=27""")
    assert payload(post(c,"/api/activities/27/registration-preview"))["conflicts"]==[]


def test_Q068(app):
    c=client(app,"D1","S02")
    payload(withdraw(app,2))
    assert scalar(app,ACTIVE)==17
    rid=payload(post(c,REG),201)["registration_id"]
    m=client(app,user="M1")
    url=ADMIN+"/26?tab=roster"
    assert "测试学生02" in page(m,url+"&state=withdrawn")
    assert "测试学生02" in page(m,url+"&page=2")
    assert scalar(app,"SELECT MAX(id) FROM registrations WHERE withdrawn_at IS NULL")==rid


def test_Q069(app):
    a,b=client(app,"L","S31"),client(app,user="S32")
    with app.app_context(), transaction() as db:
        db.execute("UPDATE activities SET wait_enabled=1 WHERE id=27")
    url=LIST.replace("/26/","/27/")
    first=payload(post(a,url))
    assert first["position"]==1 and payload(post(b,url))["position"]==2
    assert payload(post(a,url))["id"]==first["id"]
    assert scalar(app,"SELECT count(*) FROM waitlist WHERE activity_id=27")==2
    assert scalar(app,ACTIVE.replace("=26","=27"))==30


def test_Q070(app):
    c,a,b,m=lineup(app)
    first=payload(a.get(LIST+"/me"))["id"]
    payload(post(a,f"{LIST}/{first}/leave"))
    assert payload(post(a,LIST))["position"]==2
    assert payload(b.get(LIST+"/me"))["position"]==1
    assert scalar(app,ACTIVE)==30
    assert scalar(app,"SELECT count(*) FROM waitlist WHERE state='held'")==0


def test_Q071(app):
    c,a,b,m=lineup(app)
    quit_one(app,c)
    assert post(b,REG).json["code"]=="REG03"
    assert payload(a.get(LIST+"/me"))["held_until"]=="2026-12-26 11:15:00"
    assert payload(b.get(LIST+"/me"))["state"]=="waiting"
    assert scalar(app,ACTIVE)==29 and "0 / 30" in page(b,"/activities/26")


def test_Q072(app):
    c,a,b,m=lineup(app)
    quit_one(app,c)
    set_clock(app,"26 11:14:59")
    wid=payload(a.get(LIST+"/me"))["id"]
    state=payload(post(a,PREVIEW,{"wait_id":wid}))
    url=f"{LIST}/{wid}/confirm"
    body={"preview_token":state["preview_token"]}
    assert payload(post(a,url,body),201)["registration_id"]==payload(post(a,url,body))["registration_id"]
    assert scalar(app,ACTIVE)==30 and scalar(app,ACTIVE+" AND student_id=33")==1
    assert scalar(app,"SELECT COUNT(*) FROM waitlist WHERE state='held'")==0


def test_Q073(app):
    c,a,b,m=lineup(app)
    quit_one(app,c)
    wid=payload(a.get(LIST+"/me"))["id"]
    set_clock(app,"26 11:15:00")
    payload(post(a,f"{LIST}/{wid}/confirm"),409,"WAIT01")
    with app.app_context():
        scan()
        scan()
    assert payload(a.get(LIST+"/me"))["state"]=="expired"
    assert payload(b.get(LIST+"/me"))["held_until"]=="2026-12-26 11:30:00"
    assert scalar(app,"SELECT COUNT(*) FROM notifications WHERE event_key LIKE 'queue.hold:%'")==2


def test_Q079(app):
    c,a,b,m=lineup(app)
    def leave(num,student):
        rid=scalar(app,"SELECT id FROM registrations WHERE student_id=?",(num+2,))
        return request_key(student,f"{REG}/{rid}/withdraw",{},f"leave{num}")
    d=client(app,user="S02")
    for _ in range(2):
        results=parallel([lambda:leave(1,c),lambda:leave(2,d)])
        assert all(payload(r)["remaining"]==0 for r in results)
        with app.app_context():
            scan()
    assert scalar(app,ACTIVE)==28
    assert all(payload(student.get(LIST+"/me"))["state"]=="held" for student in (a,b))
    assert scalar(app,"SELECT COUNT(*) FROM waitlist WHERE state='held'")==2
    assert scalar(app,"SELECT COUNT(*) FROM notifications WHERE event_key LIKE 'queue.hold:%'")==2
