from app.db import get_db
from tests.acceptance.account_checks import add_grant, guest
from tests.integration.test_account_boundaries import accounts
from tests.support import payload,post,scalar

ROOT="/api/recovery/"


def test_manual_controls_and_single_issuance(app):
    reviewer=accounts(app)
    add_grant(app,"system")
    c=guest(app)
    data=dict(identifier="stu01",reason="无法使用邮箱")
    req=payload(post(c,ROOT+"tickets",data),201)
    cred=dict(credential=req["credential"])
    path=f"/api/admin/reviews/{req['id']}/decision"
    payload(post(c,ROOT+"tickets",data),409,"TKT01")
    payload(post(c,ROOT+"supplement",dict(cred,reason="补充")),409,"TKT01")
    payload(post(reviewer,path,dict(action="supplement",comment="请补充说明",version=1)))
    payload(post(c,ROOT+"supplement",dict(cred,reason="补充内容")))
    assert scalar(app,"SELECT reason FROM tickets")=="无法使用邮箱\n补充内容"
    payload(post(reviewer,path,dict(action="approve",version=3)))
    for action in ("withdraw","supplement"):
        payload(post(c,ROOT+action,cred),409,"TKT01")
    assert not scalar(app,"SELECT count(*) FROM challenges")
    result=payload(post(c,ROOT+"status",cred))
    assert result["state"]=="approved" and result["code"]
    again=payload(post(c,ROOT+"status",cred))
    assert again["issued"] and "code" not in again
    assert scalar(app,"SELECT count(*) FROM challenges")==1


def test_disabled_manual_and_admin_reset_invalidates_codes(app):
    admin=accounts(app)
    c=guest(app)
    with app.app_context():
        get_db().execute("UPDATE users SET enabled=0 WHERE id=4")
        get_db().execute("UPDATE users SET mobile='13900000012' WHERE id=3")
    payload(post(c,ROOT+"tickets",dict(identifier="stu02",reason="停用测试")),403,"AUTH06")
    payload(post(c,ROOT+"challenges",dict(identifier="stu01",channel="mobile")))
    old=payload(c.get("/api/demo/inbox"))
    payload(post(admin,"/api/admin/students/3/reset-password",dict(version=1)))
    payload(post(c,ROOT+"verify",old),422,"AUTH09")
