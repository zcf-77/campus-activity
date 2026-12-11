"""活动开放范围。组间取并集，同组内非空条件同时满足。"""
import json

from app.common.errors import BusinessError

KEYS = ("college", "major", "entry_year", "class_name")
LABELS = ("学院", "专业", "年级", "班级")


def parse(raw):
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (ValueError, RecursionError):
            raise BusinessError("REQ01") from None
    if not isinstance(raw, list) or len(raw) > 50:
        raise BusinessError("REQ01")
    options = []
    for rule in raw:
        if not isinstance(rule, dict) or rule.keys() - set(KEYS):
            raise BusinessError("REQ01")
        row = []
        for field in KEYS:
            value = rule.get(field, "")
            if not isinstance(value, str) or len(value) > 100:
                raise BusinessError("REQ01")
            row.append(value.strip())
        if not any(row) or (row[2] and not (row[2].isascii() and row[2].isdigit() and len(row[2]) == 4)):
            raise BusinessError("ACT01", {"scopes": "请指定范围，入学年份请用四位数字"})
        if (row[1] or row[3]) and not row[0]:
            raise BusinessError("ACT01", {"scopes": "限定专业或班级时请先选择学院"})
        if row[3] and not all(row[:3]):
            raise BusinessError("ACT01", {"scopes": "请先指定学院、专业和年级"})
        options.append(tuple(row))
    return sorted(set(options))


def rules(db, aid):
    return [tuple(r) for r in db.execute("""
        SELECT college,major,entry_year,class_name FROM activity_scopes
        WHERE activity_id=? ORDER BY college,major,entry_year,class_name""", (aid,))]


def save(db, aid, options):
    db.execute("DELETE FROM activity_scopes WHERE activity_id=?", (aid,))
    db.executemany("INSERT INTO activity_scopes VALUES(?,?,?,?,?)", [(aid, *row) for row in options])


def describe(options):
    return " 或 ".join(" / ".join(v for v in row if v) for row in options) or "全校"


def matches(options, student):
    return not options or any(all(not value or value == str(student[field] or "")
                                  for field, value in zip(KEYS, row)) for row in options)


def eligible(db, aid, uid):
    user = db.execute("SELECT * FROM users WHERE id=? AND enabled=1 AND role='student'", (uid,)).fetchone()
    return bool(user and matches(rules(db, aid), user))
