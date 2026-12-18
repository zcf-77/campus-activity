"""统计、权限移交及异常恢复验收。"""
import json
import re
import sqlite3
from uuid import uuid4

import pytest

from app.db import get_db
from app.inbox.reminders import scan
from app.settings import current
from tests.conftest import app, load_snapshot, set_clock, add_activity, _participation
from tests.integration.test_admin_edit import edit_values
from tests.integration.test_admin_publish import _preview
from tests.integration.test_notices_v2 import ROOT, DATA
from tests.integration.test_queue_v3 import LIST, full, quit_one
from tests.integration.test_settings_v3 import settings
from tests.support import CODE, REG, SETTLE, TOKEN, client, post, payload, page, rows, scalar
from credit_checks import fixture, ticket, adjustment, state
from credit_full_checks import ADMIN, d4, db_exec, historical, supervisor, xlsx

STATS="/admin/statistics"
EXPORT="/api/admin/statistics/export"


def test_q141(app):
    owner=client(app,"D1","M1")
    with app.app_context():
        db=get_db()
        add_activity(db,27)
        _participation(db,27,range(1,31))
        add_activity(db,28)
        add_activity(db,29,draft=True)
        db.execute("UPDATE activities SET title=title||'培训' WHERE id IN (27,28)")
    home=page(owner,"/admin")
    assert '已发布活动</p><div class="num">2<' in home and '报名总人次</p><div class="num">48<' in home
    href=re.search(r'href="([^"]+)">参与学生 30 人',home)[1].replace("&amp;","&")
    detail=page(owner,href)
    assert '讲座交流会培训' in detail and '阅读沙龙' not in detail and '校友分享会培训' not in detail
    assert '参与人次　<strong>48' in detail and '去重人数　<strong>30' in detail


def test_q142(app):
    owner,_=d4(app)
    for num in [1,2,1]:
        html=page(owner,f"/admin/attendance?activity_id=26&page={num}")
        assert html.count('data-k="报名时间"')==(20 if num==1 else 10)
        for label,value in [('有效报名',30),('已签到',27),('签到率','90%')]:
            assert f'{label}</p><div class="num">{value}<' in html


def test_q143(app):
    tid,owner,url,data=adjustment(app)
    payload(post(owner,url+"/decision",data))
    html=page(owner,STATS+"?activity_id=26")
    assert "原发 56 分，调整 -1 分" in html and '净积分　<strong>55' in html
    result=xlsx(owner,EXPORT,{"activity_id":26})
    assert len(result)==3 and result[1][6:]==result[-1][6:]==(56,-1,55)
    assert '净额 55 分' in page(owner,"/admin/settlements?status=settled&activity_id=26")


def test_q144(app):
    fixture(app,True)
    db_exec(app,"UPDATE users SET college=CASE WHEN id<=30 THEN '甲院' ELSE '乙院' END WHERE role='student'")
    manager=supervisor(app,3,"college")
    db_exec(app,"UPDATE grants SET scope='甲院' WHERE user_id=103")
    html=page(manager,STATS+"?college=甲院")
    assert "去重人数　<strong>28" in html and "乙院" not in html and "测试学生29" not in html
    assert "/admin/activities/26" not in html
    payload(post(manager,EXPORT+"-preview",dict(college="乙院")),404,"RES01")
    assert manager.get(STATS+"?college=乙院").status_code==404
    assert xlsx(manager,EXPORT,dict(college="甲院"))[-1][2:4]==(28,28)


def test_q145(app):
    owner=client(app,"D0","M1")
    html=page(owner,STATS+"?from_date=2026-01-01&to_date=2026-01-02")
    assert "所选范围没有匹配的活动" in html and 'href="/admin/statistics">重置' in html
    assert 'href="/admin/statistics">清除筛选' in html
    assert "当前范围暂无活动" in page(owner,STATS)
    with app.app_context():
        add_activity(get_db())
    assert '签到率　<strong>—' in page(owner,STATS)


def test_q146(app):
    owner=client(app,"D1","M1")
    manager=supervisor(app,5,"system")
    data=dict(edit_values(app),location="图书馆")
    preview=payload(_preview(owner,dict(data,activity_id=26)))
    result=owner.post("/admin/activities/26",data=dict(data,csrf_token=TOKEN,request_key="edited",
                                                       preview_token=preview["preview_token"]))
    assert result.status_code==303 and scalar(app,"SELECT location FROM activities")=="图书馆"
    log=payload(manager.get("/api/admin/audit?q=activity"))["records"]
    row=next(r for r in log if r["action"]=="update")
    assert (row["actor_id"],row["target_type"],str(row["target_id"]),row["outcome"],row["created_at"])==(
        1,"activity","26","success","2026-12-26 10:00:00")
    payload(client(app,user="M2").get("/api/admin/audit"),403,"AUTH03")


def test_q147(app):
    owner,_=d4(app)
    manager=supervisor(app,5,"system")
    db_exec(app,"UPDATE users SET mobile='13900000001',email='u01@example.org' WHERE id=3")
    student=client(app)
    payload(post(student,"/api/recovery/challenges",dict(identifier="stu01",channel="mobile")))
    challenge=payload(student.get("/api/demo/inbox"))
    code=payload(owner.get(CODE))["checkin_code"]
    public=payload(owner.get(ADMIN+"/attendance?full_screen=1"))
    assert "members" not in public and code not in str(public)
    assert len(xlsx(owner,ADMIN+"/export",dict(type="roster",state="active")))==31
    audit=payload(manager.get("/api/admin/audit"))["records"]
    assert any(r["actor_id"]==1 and r["action"]=="export" and str(r["target_id"])=="26" for r in audit)
    for secret in (code,challenge["code"],"13900000001","u01@example.org","Test519!"):
        assert secret not in str(audit)


def test_q148(app):
    historical(app,"2026-12-25 16:05:00")
    manager=supervisor(app,5,"system")
    student=client(app)
    before=[tuple(r) for r in rows(app,"SELECT * FROM point_records ORDER BY id")]
    with app.app_context():
        version=current(get_db())["version"]
    payload(settings(manager,dict(term_start="2026-12-26",term_end="2027-01-30",version=version,demo=True)))
    html=page(student,"/me/points")
    assert 'data-testid="points-total">7<' in html and '本学期净额</small></a><div class="num">2<' in html
    assert [tuple(r) for r in rows(app,"SELECT * FROM point_records ORDER BY id")]==before


def test_q149(app):
    owner=client(app,"D0","M1")
    manager=supervisor(app,5,"system")
    with app.app_context():
        before=current(get_db())
    data=dict(term_start="2027-01-31",term_end="2026-12-26",demo=False,version=before["version"])
    payload(settings(manager,data),422,"REQ04")
    payload(settings(owner,dict(data,term_start="2026-08-01")),403,"AUTH03")
    with app.app_context():
        assert current(get_db())==before


def test_q150(app):
    c,a,b=full(app)
    supervisor(app,5,"system")
    payload(post(a,LIST))
    payload(post(b,LIST))
    quit_one(app,c)
    before=scalar(app,"SELECT count(*) FROM notifications WHERE event_key LIKE 'queue.hold:%'")
    assert before==1
    set_clock(app,"26 12:01:00")
    with app.app_context():
        scan()
        scan()
    assert not scalar(app,"SELECT count(*) FROM waitlist WHERE state IN ('held','waiting')")
    assert scalar(app,"SELECT count(*) FROM notifications WHERE event_key LIKE 'queue.hold:%'")==before
    assert scalar(app,"SELECT count(*) FROM registrations WHERE withdrawn_at IS NULL")==29


def test_q151(app):
    m=client(app,"D2","M1")
    c=client(app,user="S30")
    receipt=payload(post(c,REG),201)
    payload(post(c,REG+f"/{receipt['registration_id']}/withdraw"))
    payload(post(c,REG),201)
    for stamp in ["26 14:00:00","27 16:00:00"]:
        set_clock(app,stamp)
        with app.app_context():
            scan()
            scan()
    result=payload(m.get("/api/me/messages"))
    assert sorted(r["title"] for r in result["items"])==sorted(["活动已满员","签到已开放","活动待结算"])


def test_q156(app):
    tid=ticket(app)
    manager=supervisor(app,4,"school")
    owner=client(app,user="M1")
    url=f"/api/admin/reviews/{tid}"
    old=dict(action="approve",version=1,comment="旧审核页面")
    system=supervisor(app,5,"system")
    payload(post(system,url+"/claim",dict(version=1)),404,"RES01")
    payload(post(system,url+"/decision",old),404,"RES01")
    html=page(manager,"/admin/reviews")
    assert "认领办理" in html and "报名 2026-12-25" in html and 'href="/admin/activities/26"' not in html
    payload(post(manager,url+"/decision",old),403,"AUTH03")
    payload(post(manager,url+"/claim",dict(version=1)))
    payload(post(owner,url+"/decision",old),409,"REV01")
    payload(post(owner,url+"/decision",dict(old,version=2)),403,"AUTH03")
    payload(post(manager,url+"/decision",dict(old,version=2,comment="核实到场")))
    payload(post(owner,url+"/decision",old),409,"REV01")
    assert state(app,tid)=="approved"
    assert [tuple(r) for r in rows(app,"SELECT action,actor_id FROM ticket_events WHERE ticket_id=? ORDER BY id",
                                   (tid,))]==[("submit",30),("claim",104),("approve",104)]
    assert scalar(app,"SELECT count(*) FROM checkins WHERE ticket_id=? AND operator_id=104",(tid,))==1
    assert scalar(app,"SELECT owner_id FROM activities")==1
    assert "管理4" in page(owner,"/admin/reviews")


def test_q157(app):
    load_snapshot(app,"D0")
    manager=supervisor(app,5,"system")
    url="/api/admin/units"
    for name in ("原桐学院","新桐学院"):
        target=payload(post(manager,url,dict(name=name,kind="college")))["id"]
    db_exec(app,"UPDATE users SET college='原桐学院' WHERE id=3")
    payload(post(manager,f"{url}/{target}/map",dict(source="原桐学院",version=1)))
    matches=payload(manager.get(url+"?q=原桐学院"))["items"]
    assert any(x["id"]==target and x["enabled"] and "原桐学院" in x["aliases"] for x in matches)
    html=page(app.test_client(),"/register")
    available=json.loads(re.search('<script id="units" type="application/json">(.*?)</script>',html,re.S)[1])
    assert not any(x["name"]=="原桐学院" for x in available)
    assert any(x["name"]=="新桐学院" and "原桐学院" in x["aliases"] for x in available)
    assert scalar(app,"SELECT college FROM users WHERE id=3")=="新桐学院"


def test_q158(app):
    owner=client(app,"D1","M1")
    manager=supervisor(app,5,"system")
    url="/api/admin/admins/1/status"
    body=dict(version=1,enabled=False)
    response=post(manager,url,body)
    payload(response,409,"REV01")
    assert "#26" in response.json["errors"]["owner"]
    assert scalar(app,"SELECT enabled FROM users WHERE id=1")==1
    transfer=payload(post(owner,ADMIN+"/transfers",dict(receiver_id=2,reason="交接")))
    payload(post(client(app,user="M2"),f"/api/admin/transfers/{transfer['transfer_id']}/decision",
                 dict(action="accept")))
    payload(post(manager,url,body))
    assert scalar(app,"SELECT enabled FROM users WHERE id=1")==0
    assert scalar(app,"SELECT owner_id FROM activities")==2


def test_q159(app):
    owner=client(app,"D1","M1")
    helper=client(app,user="M2")
    url=ADMIN+"/collaborators"
    payload(post(owner,url,dict(user_id=2,task="checkin")))
    assert payload(helper.get(CODE))["checkin_code"]=="021486"
    assert helper.get("/admin/activities/26/edit").status_code==404
    assert helper.get(SETTLE).status_code==404
    assert post(helper,ADMIN+"/export-preview",dict(type="roster")).status_code==404
    headers={"X-CSRF-Token":TOKEN,"Idempotency-Key":uuid4().hex}
    payload(owner.delete(url+"/2",json={},headers=headers))
    payload(helper.get(CODE),404,"RES01")
    payload(helper.get(ADMIN+"/attendance"),404,"RES01")


def test_q160(app):
    owner=client(app,"D1","M1")
    manager=supervisor(app,5,"system")
    data=dict(DATA,planned_at="2026-12-26T11:00")
    token=payload(post(owner,ROOT+"/preview",data))["preview_token"]
    plan=payload(post(owner,ROOT,dict(data,preview_token=token)))
    key=f"dispatch:{plan['plan_id']}"
    db_exec(app,"""CREATE TRIGGER fail_send BEFORE INSERT ON recipients WHEN NEW.user_id=12
                 BEGIN SELECT RAISE(ABORT,'delivery fault'); END""")
    set_clock(app,"26 11:00:00")
    with app.app_context(),pytest.raises(sqlite3.Error):
        scan()
    db_exec(app,"DROP TRIGGER fail_send")
    assert not scalar(app,"SELECT count(*) FROM notifications WHERE event_key=?",(key,))
    jobs=payload(manager.get("/api/admin/jobs"))["jobs"]
    assert jobs[0]["state"]=="failed" and jobs[0]["can_retry"]
    payload(post(manager,f"/api/admin/jobs/{jobs[0]['id']}/retry"))
    with app.app_context():
        scan()
    assert scalar(app,"SELECT count(*) FROM notifications WHERE event_key=?",(key,))==1
    recipients=rows(app,"""SELECT r.user_id FROM recipients r JOIN notifications n ON n.id=r.notice_id
                            WHERE n.event_key=? ORDER BY r.user_id""",(key,))
    assert [r[0] for r in recipients]==list(range(4,22))
