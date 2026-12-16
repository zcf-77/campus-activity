from app.db import get_db
from tests.acceptance.account_checks import guest, profile
from tests.integration.test_students_v2 import headers
from tests.integration.test_account_boundaries import accounts, upload
from tests.acceptance.identity_full_checks import workbook
from tests.support import payload, post, scalar

REGISTER="/api/auth/register"
STUDENTS="/api/admin/students"


def catalog(app):
    admin=accounts(app)
    with app.app_context():
        db=get_db()
        for prefix,year in (("甲","2025"),("乙","2026")):
            parent=None
            for kind,name in (("college",prefix+"院"),("major",prefix+"专业"),
                              ("grade",year),("class",prefix+"班")):
                parent=db.execute("INSERT INTO units(kind,name,parent_id) VALUES(?,?,?)",
                                  (kind,name,parent)).lastrowid
    return admin


def test_preflight_and_directory_consistency(app):
    catalog(app)
    c=guest(app)
    data=dict(profile(),class_name="甲班")
    check={k:v for k,v in data.items() if k not in ("password","confirm")}
    payload(post(c,REGISTER+"/check",check))
    assert scalar(app,"SELECT count(*) FROM users")==34
    for field,wrong in (("major","乙专业"),("entry_year",2026),("class_name","乙班")):
        for url,body in ((REGISTER,data),(REGISTER+"/check",check)):
            result=post(c,url,{**body,field:wrong})
            payload(result,422,"USR01")
            assert field in result.json["errors"]
    payload(post(c,REGISTER,data),201)
    payload(post(c,REGISTER+"/check",dict(identity="admin",name="教师",identifier=data["identifier"])),409,"USR03")
    payload(post(c,REGISTER+"/check",dict(check,identifier="new",email="new@example.org")),409,"USR03")


def test_admin_affiliation(app):
    catalog(app)
    c=guest(app)
    d=dict(profile("admin"),department="甲院",unit_type="department")
    payload(post(c,REGISTER,d),422,"USR01")
    uid=payload(post(c,REGISTER,dict(d,unit_type="college")),201)["user_id"]
    assert scalar(app,"SELECT unit_type FROM users WHERE id=?",(uid,))=="college"


def test_manager_and_import_same_rules(app):
    c=catalog(app)
    d=dict(name="同学",student_no="111",college="甲院",major="甲专业",entry_year=2025,class_name="甲班")
    for field,value in (("student_no","20 25"),("major","乙专业")):
        invalid={**d,field:value}
        payload(post(c,STUDENTS,invalid),422,"USR01")
        row=[invalid[k] for k in ("student_no","name","college","major","class_name")]+["2025"]
        payload(upload(c,workbook([row])),422,"USR04")
    uid=payload(post(c,STUDENTS,d),201)["id"]
    path=f"{STUDENTS}/{uid}"
    payload(c.patch(path,json={"class_name":"乙班","version":1},headers=headers()),422,"USR01")
    payload(c.patch(path,json={"entry_year":"","version":1},headers=headers()))
    assert payload(c.get(path))["entry_year"] is None
