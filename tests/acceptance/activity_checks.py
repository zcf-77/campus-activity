from io import BytesIO
from uuid import uuid4
from PIL import Image
from tests.conftest import app, set_clock
from tests.support import client, payload, page, post, scalar, REG, ADMIN, FORM, TOKEN
from tests.integration.test_queue_v3 import full, quit_one, LIST, PREVIEW
from tests.integration.test_queue_race import parallel
from app.registrations.queue import scan

API = "/api/admin/activities/26"
NEW = "/api/admin/activities/preview"
ACTIVE = "SELECT COUNT(*) FROM registrations WHERE activity_id=26 AND withdrawn_at IS NULL"


def preview(c, version=1, **data):
    return post(c, NEW, dict(data, activity_id=26, version=version, action="update"))


def submit(c, token, version=1, **data):
    return c.post(ADMIN+"/26", data=dict(data, csrf_token=TOKEN, request_key=uuid4().hex,
                  version=str(version), action="update", preview_token=token))


def change(c, version=1, **data):
    token = payload(preview(c, version, **data))["preview_token"]
    assert submit(c, token, version, **data).status_code == 303


def test_Q052(app):
    m = client(app, "D3", "M1")
    change(m, end_at="2026-12-26T17:00")
    assert preview(m, 2, end_at="2026-12-26T15:00").json["code"] == "ACT11"
    change(m, 2, checkin_end="2026-12-26T14:45")
    assert scalar(app,"SELECT checkin_end FROM activities") == "2026-12-26 14:45:00"
    other = client(app, "D4", "M1")
    assert preview(other, checkin_end="2026-12-26T14:45").json["code"] == "ACT07"


def test_Q057(app):
    m = client(app,"D0","M1")
    image = BytesIO()
    Image.new("RGB",(128,72),"red").save(image,format="JPEG")
    valid = image.getvalue()
    def upload(url, raw, **params):
        data = dict(FORM,category="志愿服务",organizer="团委",csrf_token=TOKEN,
                    request_key=uuid4().hex,cover=(BytesIO(raw),"poster.jpg"),**params)
        return m.post(url,data=data)
    for raw in (valid+b"x"*5000001,b"invalid"):
        result = upload(NEW,raw)
        if result.status_code == 200:
            result = upload(ADMIN,raw,preview_token=payload(result)["preview_token"])
        assert result.status_code in (413,422)
        assert scalar(app,"SELECT COUNT(*) FROM activities") == 0
    token = payload(upload(NEW,valid))["preview_token"]
    assert upload(ADMIN,valid,preview_token=token).status_code == 303
    aid = scalar(app,"SELECT id FROM activities")
    c = client(app)
    assert f"/api/activities/{aid}/cover" in page(c,f"/activities/{aid}")
    photo = Image.open(BytesIO(c.get(f"/api/activities/{aid}/cover").data))
    assert photo.size == (1280,720) and photo.getpixel((640,360))[0] > 245


def test_Q060(app):
    c = client(app,"D1","M1")
    token = payload(preview(c, location="乙楼"))["preview_token"]
    change(c,location="甲楼")
    assert submit(c,token,location="乙楼").status_code == 409
    assert scalar(app,"SELECT location FROM activities") == "甲楼"
    assert scalar(app,"SELECT COUNT(*) FROM recipients") == 18


def test_Q063(app):
    m = client(app,"D2","M1")
    s = client(app,user="S30")
    token = payload(preview(m,capacity="29"))["preview_token"]
    result, join = parallel([lambda: submit(m,token,capacity="29"),lambda: post(s,REG)])
    assert (result.status_code,join.status_code) in ((303,409),(409,201))
    assert scalar(app,ACTIVE) == scalar(app,"SELECT capacity FROM activities") == (29 if result.status_code==303 else 30)


def cancel_request(m):
    data = {"version":1,"reason":"临时停用"}
    data["preview_token"] = payload(post(m, API+"/cancel-preview", data))["preview_token"]
    return data


def test_Q067(app):
    m = client(app,"D1","M1")
    s = client(app)
    old = cancel_request(m)
    payload(post(s, REG),201)
    payload(post(m,API+"/cancel",old),409,"REV02")
    assert payload(post(m,API+"/cancel", cancel_request(m)))["count"] == 19
    assert post(client(app,user="S20"),REG).json["code"] == "ACT10"
    assert scalar(app,"SELECT COUNT(*) FROM recipients r JOIN notifications n ON n.id=r.notice_id WHERE n.event_key='activity-cancel:26'") == 19


def lineup(app):
    c, a, b = full(app)
    for s in (a,b):
        payload(post(s,LIST))
    return c,a,b,client(app,user="M1")


def confirm(s):
    row = payload(s.get(LIST+"/me"))
    state = payload(post(s, PREVIEW, {"wait_id":row["id"]}))
    return payload(post(s,f"{LIST}/{row['id']}/confirm",{"preview_token":state["preview_token"]}),201)


def test_Q076(app):
    c,a,b,m = lineup(app)
    change(m,capacity="32")
    assert scalar(app,"SELECT COUNT(*) FROM waitlist WHERE state='held'") == 2
    roster = page(m,"/admin/attendance?activity_id=26")
    assert "测试学生31" in roster and "测试学生32" in roster
    assert confirm(a)["registration_id"] != confirm(b)["registration_id"]
    assert scalar(app,ACTIVE) == 32
    assert scalar(app,"SELECT COUNT(*) FROM waitlist WHERE state='confirmed'") == 2


def test_Q077(app):
    c,a,b,m = lineup(app)
    quit_one(app,c)
    assert preview(m,capacity="29").json["code"] == "ACT09"
    assert scalar(app,ACTIVE)==29 and payload(a.get(LIST+"/me"))["state"] == "held"


def test_Q078(app):
    c,a,b,m = lineup(app)
    quit_one(app,c)
    wid = payload(a.get(LIST+"/me"))["id"]
    payload(post(m,API+"/cancel",cancel_request(m)))
    assert post(a,f"{LIST}/{wid}/confirm").json["code"] == "ACT10"
    set_clock(app,"26 11:16:00")
    with app.app_context():
        scan()
    assert scalar(app,ACTIVE)==29
    assert scalar(app,"SELECT COUNT(*) FROM waitlist WHERE state='cancelled'") == 2
    assert scalar(app,"SELECT COUNT(*) FROM notifications WHERE event_key LIKE 'queue.hold:%'") == 1


def withdraw(app,num):
    rid = scalar(app,"SELECT id FROM registrations WHERE student_id=? AND withdrawn_at IS NULL",(num+2,))
    return post(client(app,user=f"S{num:02}"),f"{REG}/{rid}/withdraw")


def test_Q048(app):
    m = client(app,"D1","M1")
    for num in range(2,20):
        payload(withdraw(app,num))
    assert scalar(app,ACTIVE) == 0
    for key,value in dict(title="新名称",category="志愿服务",organizer="新单位",points="3").items():
        assert preview(m,**{key:value}).json["code"] == "ACT07"
    change(m,description="新介绍")
    assert scalar(app,"SELECT description FROM activities")=="新介绍"


def test_Q049(app):
    m = client(app,"D1","M1")
    token = payload(preview(m,location="东楼"))["preview_token"]
    payload(post(client(app,user="S20"), REG),201)
    assert submit(m,token,location="东楼").status_code==409
    assert payload(preview(m,location="东楼"))["affected_count"]==19
    assert scalar(app,"SELECT location FROM activities")==FORM["location"]
    assert scalar(app,"SELECT COUNT(*) FROM notifications")==1


def test_Q050(app):
    m = client(app,"D1","M1")
    set_clock(app,"26 13:00:00")
    change(m,start_at="2026-12-27T14:00",end_at="2026-12-27T16:00",
           checkin_start="2026-12-27T14:00",checkin_end="2026-12-27T14:30")
    assert scalar(app,"SELECT count(*) FROM recipients")==18
    set_clock(app,"27 13:59:00")
    payload(withdraw(app,2))
    payload(post(client(app),REG),409,"REG02")
    assert scalar(app, ACTIVE)==17


def test_Q051(app):
    m = client(app,"D1","M1")
    change(m,location="东楼")
    payload(post(client(app),REG),201)
    set_clock(app,"26 12:00:00")
    payload(withdraw(app,2))
    payload(withdraw(app,1),409,"REG05")


def test_Q074(app):
    c,a,b,m = lineup(app)
    quit_one(app,c)
    wid = payload(a.get(LIST+"/me"))["id"]
    set_clock(app,"26 11:03:00")
    payload(post(a,f"{LIST}/{wid}/leave"))
    assert payload(b.get(LIST+"/me"))["held_until"]=="2026-12-26 11:18:00"
    assert scalar(app,ACTIVE+" AND student_id=33")==0


def test_Q075(app):
    c,a,b,m = lineup(app)
    set_clock(app,"26 11:55:00")
    quit_one(app,c)
    row = payload(a.get(LIST+"/me"))
    assert row["held_until"]=="2026-12-26 12:00:00"
    set_clock(app,"26 12:00:00")
    assert post(a,f"{LIST}/{row['id']}/confirm").status_code==409
    assert post(b,LIST).status_code==409
    assert scalar(app,ACTIVE+" AND student_id IN (33,34)")==0
    assert scalar(app,"SELECT COUNT(*) FROM waitlist WHERE state IN ('waiting','held')")==0


def test_Q080(app):
    m = client(app,"D1","M1")
    change(m,location="东楼")
    assert scalar(app,"SELECT COUNT(*) FROM recipients")==18
    set_clock(app,"26 13:59:59")
    payload(withdraw(app,2))
    set_clock(app,"26 14:00:00")
    payload(withdraw(app,3),409,"REG05")
