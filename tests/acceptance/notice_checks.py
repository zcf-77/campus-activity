"""从仓库根目录运行 python -m pytest tests/acceptance/notice_checks.py。"""
import pytest
from tests.conftest import app, set_clock
from tests.support import client, payload, post, scalar
from tests.integration.test_delivery_boundaries import DATA, publish, MESSAGES, NOTICES
from app.db import get_db
from app.notices.plans import scan


def test_q121(app):
    m=client(app,"L","M1")
    target=dict(DATA,activity_id=28,scope="promo")
    payload(post(m,NOTICES+"/preview",target),404,"RES01")
    assert publish(client(app,user="M2"),target)["count"]==32


def test_q124(app):
    m=client(app,"D3","M1")
    result=publish(m,dict(DATA,scope="selected",students=["stu01","stu28","stu01","stu31"]))
    assert result["count"]==2
    assert scalar(app,"SELECT count(*) FROM recipients WHERE user_id IN (3,30)")==2


def test_q125(app):
    m=client(app,"D1","M1")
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


@pytest.mark.parametrize("event",["withdraw","cancel","transfer"])
def test_q133_135(app,event):
    m=client(app,"D1","M1")
    target=dict(DATA,planned_at="2026-12-26T11:00")
    preview=payload(post(m,NOTICES+"/preview",target))
    plan=payload(post(m,NOTICES,dict(target,preview_token=preview["preview_token"])))
    set_clock(app,"26 10:30:00")
    with app.app_context():
        db=get_db()
        if event=="withdraw":
            db.execute("UPDATE registrations SET withdrawn_at='2026-12-26 10:30:00' WHERE student_id=4")
        elif event=="cancel":
            db.execute("UPDATE activities SET status='cancelled',checkin_code=NULL,cancelled_at='2026-12-26 10:30:00',cancel_reason='取消'")
        else:
            db.execute("UPDATE activities SET owner_id=2")
        set_clock(app,"26 11:00:00")
        scan()
        assert scalar(app,"SELECT state FROM dispatch_plans")=="review"
        assert not scalar(app,"SELECT count(*) FROM notifications WHERE kind='activity'")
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
    payload(post(m,path+"/withdraw"))
    payload(s.get(entry),404,"RES01")
    payload(post(m,path+"/remind"),409,"MSG03")
