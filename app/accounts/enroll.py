import re
from app.auth.passwords import validate_password
from flask import render_template, request
from werkzeug.security import generate_password_hash

from app.common.clock import now
from app.common.errors import BusinessError
from app.common.responses import ok
from app.common.v2 import audit
from app.db import get_db, transaction
from . import bp
from .affiliation import check_student, unit_type

BASIC = {"name","identifier","email","mobile"}
STUDENT = {"college","major","entry_year","class_name"}
ADMIN = {"department","job"}


def directory():
    return [dict(r) for r in get_db().execute(
        """SELECT id,name,parent_id,kind,
           coalesce((SELECT group_concat(old_name,'、') FROM unit_aliases WHERE unit_id=units.id),'') aliases
           FROM units WHERE enabled=1 ORDER BY id""")]


def validate(row, role, partial=False):
    required = BASIC | (STUDENT if role == "student" else ADMIN)
    if not partial and not required <= row.keys():
        raise BusinessError("USR01", {k:"请填写此项" for k in sorted(required-row.keys())})
    optional = {"gender","intro"} | ({"unit_type"} if role == "admin" else set())
    if row.keys() - required - optional:
        raise BusinessError("REQ01")
    result = {}
    for key,value in row.items():
        text = str(value).strip() if type(value) in (str,int) else ""
        if (not text and key in required or text and key!="intro" and not text.isprintable()
                or len(text) > {"identifier":32,"name":50,"intro":500,"email":254}.get(key,100)
                or key=="entry_year" and (not re.fullmatch("[0-9]{4}",text) or not 1900 <= int(text) <= int(now()[:4])+1)
                or key=="email" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",text)
                or key=="mobile" and not re.fullmatch("1[3-9][0-9]{9}",text)
                or key=="identifier" and not re.fullmatch("[A-Za-z0-9_-]+",text)):
            raise BusinessError("USR01",{key:"请检查此项的格式和长度"})
        if key=="unit_type" and text not in ("college","department"):
            raise BusinessError("USR01", {key:"请选择单位类型"})
        if key=="identifier":
            result["account"]=text
            if role=="student":
                result["student_no"]=text
        else:
            result[key]=text
    return result


def validate_registration(db, values, role):
    if role == "student":
        check_student(db,values)
    else:
        values["unit_type"]=unit_type(db,values["department"],values.get("unit_type"))
    unique(db,values)


def unique(db, values, uid=0):
    seen = set()
    for key in ("account","student_no","email","mobile"):
        value=values.get(key)
        if not value or key=="student_no" and value==values.get("account"):
            continue
        norm=value.casefold()
        if norm in seen or db.execute("""SELECT 1 FROM users WHERE id<>? AND
            ? IN (lower(account),lower(student_no),lower(email),mobile)
            UNION SELECT 1 FROM identifiers WHERE user_id<>? AND normalized=?""",
            (uid,norm,uid,norm)).fetchone():
            raise BusinessError("USR03", {key:"此标识已使用，请登录或找回密码"})
        seen.add(norm)


def reindex(db, uid):
    db.execute("DELETE FROM identifiers WHERE user_id=?", (uid,))
    row=db.execute("SELECT account,student_no,email,mobile FROM users WHERE id=?", (uid,)).fetchone()
    keys={v.casefold():k for k,v in dict(row).items() if v}
    db.executemany("INSERT INTO identifiers(normalized,user_id,kind) VALUES(?,?,?)",
                   [(value,uid,key) for value,key in keys.items()])


@bp.get("/register")
def public_signup():
    return render_template("auth/register.html", units=directory())


@bp.post("/api/auth/register/check")
def public_check():
    data=request.get_json().copy()
    role=data.pop("identity",None)
    if role not in ("student","admin"):
        raise BusinessError("REQ01")
    if data.keys()=={"name","identifier"}:
        unique(get_db(),validate(data,role,partial=True))
    else:
        validate_registration(get_db(),validate(data,role),role)
    return ok({"available":True})


@bp.post("/api/auth/register")
def public_register():
    data=request.get_json().copy()
    role=data.pop("identity",None)
    if role not in ("student","admin"):
        raise BusinessError("REQ01")
    password=data.pop("password",None)
    confirm=data.pop("confirm",None)
    profile=data.pop("profile",{})
    if not isinstance(profile,dict) or data.keys() & profile.keys():
        raise BusinessError("REQ01")
    values=validate({**data,**profile},role)
    validate_password(password,confirm,values)
    digest=generate_password_hash(password)
    with transaction() as db:
        validate_registration(db,values,role)
        cols=",".join(values)
        args=",".join("?" for _ in values)
        uid=db.execute(f"INSERT INTO users(role,password_hash,{cols}) VALUES(?,?,{args})",
                       (role,digest,*values.values())).lastrowid
        reindex(db,uid)
        audit(db,"register_account","user",uid,{"role":role})
    return ok(dict(user_id=uid,login_hint=values["account"]),status=201)
