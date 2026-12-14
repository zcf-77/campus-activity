from io import BytesIO
from openpyxl import load_workbook
from tests.conftest import app
from tests.support import client,payload,post,scalar
from tests.integration.test_account_boundaries import status
from credit_checks import ticket,fixture,decide
from app.db import get_db


def test_q156(app):
    tid=ticket(app)
    m=client(app,user="M1")
    receiver=client(app,user="M2")
    tr=payload(post(m,"/api/admin/activities/26/transfers",dict(receiver_id=2,reason="接手")))
    payload(post(receiver,f"/api/admin/transfers/{tr['transfer_id']}/decision",dict(action="accept")))
    def version():
        return scalar(app,"SELECT version FROM tickets WHERE id=?",(tid,))
    payload(post(receiver,f"/api/admin/reviews/{tid}/claim",dict(version=version())))
    payload(decide(app,tid,"approve","核准",version()),404,"RES01")
    payload(decide(app,tid,"approve","核准",version(),"M2"))
    assert scalar(app,"SELECT count(*) FROM checkins")==28
    assert scalar(app,"SELECT count(*) FROM ticket_events WHERE actor_id=2 AND action='claim'")==1


def test_q108(app):
    fixture(app,True)
    with app.app_context():
        get_db().execute("INSERT INTO admin_grants VALUES (2,'student_manage','2026-12-01 00:00:00')")
    manager=client(app,user="M2")
    disabled=status(manager,30,False,1)
    owner=client(app,user="M1")
    args=dict(activity_id=26,from_date="2026-12-27",to_date="2026-12-27")
    endpoint="/api/admin/settlements/export"
    data=payload(post(owner,endpoint+"-preview",args))
    result=post(owner,endpoint,dict(args,preview_token=data["preview_token"]))
    bookings=list(load_workbook(BytesIO(result.data)).active.values)[1:]
    assert len(bookings)==28 and sum(x[4] for x in bookings)==56
    status(manager,30,True,disabled["version"])
    assert scalar(app,"SELECT sum(amount) FROM credit_ledger WHERE student_id=30")==2
    from tests.conftest import PASSWORD
    import re
    c=app.test_client()
    token=re.search('name="csrf_token" value="([^"]+)',c.get('/login').text)[1]
    assert c.post("/login",data=dict(account="stu28",password=PASSWORD,csrf_token=token)).status_code==303
    assert 'data-testid="points-total">2<' in c.get('/me/points').text
