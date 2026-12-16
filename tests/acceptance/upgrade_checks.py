"""历史库、旧凭据和参与数据。所有数据库和头像仅在 pytest 临时目录创建。"""
import sqlite3

import pytest
from PIL import Image
from werkzeug.security import generate_password_hash

from app import create_app, migrations
from app.db import get_db
from config import ROOT
from tests.conftest import PASSWORD
from tests.support import REG, TOKEN, client, post, payload, scalar
from account_checks import guest, login, profile
from tests.integration.test_students_v2 import headers


def old_database(path):
    db=sqlite3.connect(path,isolation_level=None)
    db.executescript((ROOT/"database/schema.sql").read_text(encoding="utf8"))
    db.execute("PRAGMA user_version=2")
    digest=generate_password_hash(PASSWORD)
    db.executemany("INSERT INTO users(account,name,role,password_hash) VALUES(?,?,?,?)",
                   [(f"admin{i:02}" if i<3 else f"stu{i-2:02}",f"成员{i}",
                     "admin" if i<3 else "student",digest) for i in range(1,35)])
    db.executescript((ROOT/"database/seed_demo.sql").read_text(encoding="utf8"))
    db.execute("UPDATE users SET avatar_key='old.jpg' WHERE id=3")
    db.execute("UPDATE users SET college='乙院',enabled=0 WHERE id=34")
    db.execute("INSERT INTO admin_grants VALUES(2,'campus_publish','2020-01-01')")
    for n in range(2):
        db.execute("""INSERT INTO notifications(kind,title,body,scope,sent_at,event_key)
                      VALUES('system','历史通知','活动','本人','2026-01-01',?)""",(str(n),))
        db.execute("INSERT INTO recipients SELECT last_insert_rowid(),3,?",("2026-01-02" if n else None,))
    return db


BASE={
    "users":"id,account,role,college,enabled,avatar_key",
    "activities":"id,owner_id,status,settled_at",
    "registrations":"id,activity_id,student_id,withdrawn_at",
    "checkins":"id,registration_id,checked_at",
    "point_records":"id,checkin_id,amount,credited_at",
    "recipients":"notice_id,user_id,read_at",
    "notifications":"id,title,body,sent_at,event_key",
    "admin_grants":"*",
}


def snapshot(db):
    return {table:[tuple(r) for r in db.execute(f"SELECT {fields} FROM {table} ORDER BY 1,2")]
            for table,fields in BASE.items()}


def test_q161_165_q168_q169(tmp_path):
    path=tmp_path/"test.db"
    db=old_database(path)
    before=snapshot(db)
    origin=list(db.execute("""SELECT r.student_id,r.activity_id,p.amount,p.credited_at FROM point_records p
              JOIN checkins c ON p.checkin_id=c.id JOIN registrations r ON c.registration_id=r.id ORDER BY p.id"""))
    db.close()
    app=create_app("test",{"DATABASE":str(path)})
    with app.app_context():
        db=get_db()
        assert not migrations.upgrade(db)
        assert snapshot(db)==before
        assert db.execute("SELECT count(*) FROM grants").fetchone()[0]==0
        assert origin==[tuple(r) for r in db.execute(
            "SELECT student_id,activity_id,amount,credited_at FROM credit_ledger ORDER BY id")]
        avatar=app.config["MEDIA_ROOT"]/"old.jpg"
        avatar.parent.mkdir(exist_ok=True,parents=True)
        Image.new("RGB",(32,32),"blue").save(avatar)
    c=guest(app)
    assert payload(login(c,"stu01"))["next"]=="/home"
    assert c.get("/api/me/avatar").data==avatar.read_bytes()
    messages=payload(c.get("/api/me/messages"))
    assert messages["unread_count"]==1 and len(messages["items"])==2
    assert [(r["id"],r["read_at"]) for r in messages["items"]]==[(2,"2026-01-02"),(1,None)]
    points=c.get("/me/points").text
    total=sum(r[2] for r in origin if r[0]==3)
    assert f'data-testid="points-total">{total}<' in points
    for _,aid,_,_ in (r for r in origin if r[0]==3):
        link=f"/activities/{aid}?from=points"
        assert link in points and c.get(link).status_code==200
    with c.session_transaction() as session:
        session["csrf_token"]=TOKEN
    assert payload(post(c,"/api/activities/1/registrations",dict(preview_token=payload(
        post(c,"/api/activities/1/registration-preview",{}))["preview_token"])),201)["remaining"]==11
    payload(c.patch("/api/me/profile",json=dict(version=1,college="甲院",major="甲专业",
                    entry_year=2025,class_name="一班"),headers=headers()))
    assert "甲院" in c.get("/me/profile").text
    g=guest(app)
    url="/api/auth/register"
    payload(post(g,url,dict(profile(),identifier="STU01")),409,"USR03")
    payload(post(g,url,profile()),201)
    assert payload(login(guest(app),"stu01"))["next"]=="/home"
    assert payload(login(guest(app),"00123","River!Beacon76"))["next"]=="/home"


def test_q161_existing_demo_does_not_gain_permissions(tmp_path):
    db=old_database(tmp_path/"demo.db")
    before=snapshot(db)
    db.close()
    app=create_app("demo",{"DATABASE":str(tmp_path/"demo.db")})
    with app.app_context():
        assert snapshot(get_db())==before
        assert not get_db().execute("SELECT * FROM grants").fetchall()


def test_q166(tmp_path,monkeypatch):
    db=old_database(tmp_path/"original.db")
    before=snapshot(db)
    folder=tmp_path/"recovered"
    folder.mkdir()
    backup=sqlite3.connect(folder/"old.db")
    db.backup(backup)
    with monkeypatch.context() as patch:
        patch.setattr(migrations,"MODULES",(*migrations.MODULES,"missing.sql"))
        with pytest.raises(FileNotFoundError):
            migrations.upgrade(db)
    assert snapshot(db)==before
    assert db.execute("pragma user_version").fetchone()[0]==2
    restored=sqlite3.connect(folder/"restored.db")
    backup.backup(restored)
    assert snapshot(restored)==before
    assert restored.execute("pragma integrity_check").fetchone()[0]=="ok"
    assert not restored.execute("pragma foreign_key_check").fetchall()
    for conn in (db,backup,restored):
        conn.close()


@pytest.mark.parametrize("mode,options",[("test",{"PORT":5000}),("test",{"DATABASE":"instance/demo.db"}),("prod",{})])
def test_q167(monkeypatch,mode,options):
    monkeypatch.setattr(sqlite3,"connect",lambda *a,**k:pytest.fail("参数校验前不应连接数据库"))
    with pytest.raises(ValueError):
        create_app(mode,options)


def test_q170(app):
    c=client(app,"D1")
    key="q170-first"
    data=dict(preview_token=payload(post(c,REG.replace("/registrations","/registration-preview"),{}))["preview_token"])
    hdr={"Idempotency-Key":key,"X-CSRF-Token":TOKEN}
    c.post(REG,json=data,headers=hdr,buffered=False).close()
    receipt="/api/me/receipts/"+key
    a=payload(c.get(receipt))
    assert a==payload(c.get(receipt)) and a["remaining"]==11
    assert payload(c.post(REG,json=data,headers=hdr))["registration_id"]==a["registration_id"]
    assert scalar(app,"SELECT count(*) FROM registrations")==19
    assert scalar(app,"SELECT count(*) FROM request_receipts WHERE request_key=?",(key,))==1


@pytest.mark.parametrize("state,url,original,changed",[
    ("D4","/api/admin/activities/26/export",dict(type="roster",state="present"),dict(state="absent")),
    ("D6","/api/admin/settlements/export",dict(from_date="2026-12-25"),dict(from_date="2026-12-26"))])
def test_q171(app,state,url,original,changed):
    c=client(app,state,"M1")
    token=payload(post(c,url+"-preview",original))["preview_token"]
    payload(post(c,url,dict(original,**changed,preview_token=token)),409,"REV02")


def test_q172(app):
    from tests.integration.test_queue_v3 import full, LIST, quit_one
    student,first,second=full(app)
    with app.app_context():
        db=get_db()
        db.execute("UPDATE users SET college='甲院' WHERE role='student'")
        db.execute("INSERT INTO activity_scopes(activity_id,college) VALUES(26,'甲院')")
    payload(post(first,LIST))
    payload(post(second,LIST))
    payload(first.patch("/api/me/profile",json=dict(version=1,college="乙院"),headers=headers()))
    quit_one(app,student)
    assert payload(first.get(LIST+"/me"))["state"]=="invalid"
    assert "不符合报名范围" in first.get("/me/messages").text
    assert payload(second.get(LIST+"/me"))["state"]=="held"
