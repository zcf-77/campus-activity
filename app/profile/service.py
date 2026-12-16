from flask import g,session
from app.accounts.enroll import validate, unique, reindex
from app.accounts.affiliation import check_student, unit_type
from app.auth.service import matches
from app.common.clock import now
from app.common.errors import BusinessError
from app.common.v2 import audit, once
from app.db import transaction
from .repository import personal_data


def update(data,image=False):
    changes=dict(data)
    version=changes.pop("version",None)
    password=changes.pop("current_password","")
    if type(version) is not int or not changes:
        raise BusinessError("REQ01")
    if "hide_time_help" in changes:
        if g.user["role"]!="admin":
            raise BusinessError("AUTH03")
        if type(changes["hide_time_help"]) is not bool or len(changes)!=1:
            raise BusinessError("USR01")
    elif not image:
        empty={k:None for k,v in changes.items() if k in ("mobile","email") and v in ("",None)}
        changes=validate({k:v for k,v in changes.items() if k not in empty},g.user["role"],True)|empty
    uid=g.user["id"]
    with transaction() as db:
        def save():
            row=dict(db.execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone())
            if row["version"]!=version:
                raise BusinessError("REV01")
            if changes.keys() & {"college","major","entry_year","class_name"}:
                check_student(db,row|changes)
            if changes.keys() & {"department","unit_type"}:
                changes["unit_type"]=unit_type(db,changes.get("department",row["department"]),changes.get("unit_type"))
            sensitive=any(k in changes and changes[k]!=row[k] for k in ("mobile","email","account","student_no"))
            if sensitive:
                if not isinstance(password,str) or not matches(row,password):
                    raise BusinessError("USR02",{"current_password":"请确认当前密码"})
                unique(db,row|changes,uid)
                db.execute("UPDATE sessions SET revoked_at=? WHERE user_id=? AND id<>?",
                           (now(),uid,session.get("device_id",0)))
                db.execute("UPDATE challenges SET status='expired' WHERE user_id=?",(uid,))
            fields=", ".join(k+"=?" for k in changes)
            db.execute(f"UPDATE users SET {fields},version=version+1 WHERE id=?",(*changes.values(),uid))
            if sensitive:
                reindex(db,uid)
            audit(db,"avatar_update" if image else "profile_update","user",uid,{"fields":list(changes)})
            return {"id":uid,"version":version+1}
        once(db,"profile",data,save)
        row=personal_data(uid)
        return {**{k:row[k] for k in ("mobile","email","hide_time_help","version")},
                "avatar_url":"/api/me/avatar" if row["avatar_key"] else None}
