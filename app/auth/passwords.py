"""创建、恢复、首次设密和自主改密共用的口令策略。"""
import re
from unicodedata import normalize

from app.common.clock import now
from app.common.errors import BusinessError

SEQUENCES = ("01234567890", "abcdefghijklmnopqrstuvwxyz", "qwertyuiop", "asdfghjkl", "zxcvbnm")
COMMON = ("password", "p@ssword", "passw0rd", "admin", "qwerty", "welcome", "iloveyou", "letmein")


def reject(message, field="new_password"):
    error = BusinessError("USR02", {field: message})
    error.message = message
    raise error


def validate_password(password, confirm, person):
    if not isinstance(password, str) or not 8 <= len(password) <= 64 or not password.strip():
        reject("密码须为 8 至 64 个字符")
    if password != confirm:
        reject("两次密码不一致", "confirm_password")
    groups = sum(any(test(c) for c in password) for test in (
        str.isupper, str.islower, str.isdecimal, lambda c: not c.isalnum() and not c.isspace()))
    if len(password) < 15 and groups < 3:
        reject("不足 15 个字符时，大小写字母、数字、特殊符号至少使用三类")
    folded = normalize("NFKC", password).casefold()
    compact = "".join(folded.split())
    if (len(set(compact)) < 4 or re.search(r"(.)\1{3}", compact)
            or re.fullmatch(r"(.+?)\1{2,}", compact)):
        reject("请避免连续重复字符或重复片段")
    if any(line[i:i+5] in compact for seq in SEQUENCES for line in (seq, seq[::-1])
           for i in range(len(line)-4)):
        reject("请避免连续的数字、字母或键盘序列")
    if any(word in compact for word in COMMON):
        reject("密码包含常见弱密码，请换一个")
    person = dict(person)
    for field in ("account", "student_no", "name", "mobile", "email"):
        value = normalize("NFKC", str(person.get(field) or "")).casefold().split("@")[0]
        if len(value) >= (2 if field == "name" else 3) and value in folded:
            reject("请勿在密码中使用姓名、账号、手机号或邮箱前缀")


def close_recovery(db, uid):
    """改密或变更登录标识后，过去签发的找回凭据不可再用于改密。"""
    stamp=now()
    db.execute("UPDATE challenges SET status='expired' WHERE user_id=?",(uid,))
    db.execute("""UPDATE tickets SET recovery_ref='used:'||recovery_ref
                  WHERE kind='recovery' AND applicant_id=? AND state='approved'
                  AND recovery_ref NOT LIKE 'used:%'""",(uid,))
    db.execute("""INSERT INTO ticket_events(ticket_id,action,from_state,to_state,comment,created_at)
                  SELECT id,'expire',state,'expired','账号凭据已变更',? FROM tickets
                  WHERE kind='recovery' AND applicant_id=? AND state IN ('pending','supplement')""",(stamp,uid))
    db.execute("""UPDATE tickets SET state='expired',version=version+1,closed_at=?,comment='账号凭据已变更'
                  WHERE kind='recovery' AND applicant_id=? AND state IN ('pending','supplement')""",(stamp,uid))
