"""只为新建的课程演示库和显式选择的旧演示库补充虚构资料。"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from secrets import token_urlsafe

from flask import current_app
from PIL import Image, ImageDraw
from werkzeug.security import generate_password_hash

from .accounts.enroll import reindex, unique

PROGRAMS = {
    "计算机与信息工程学院": "软件工程 计算机科学与技术 网络工程 人工智能 数据科学与大数据技术",
    "经济与金融学院": "金融学 国际经济与贸易 经济学 金融科技",
    "会计学院": "会计学 财务管理 审计学 资产评估",
    "管理学院": "市场营销 工商管理 物流管理 电子商务 人力资源管理",
    "外国语学院": "英语 日语 商务英语 西班牙语",
    "法学院": "法学 知识产权 社会工作",
    "人文学院": "汉语言文学 新闻学 网络与新媒体 广告学",
    "艺术与设计学院": "视觉传达设计 环境设计 数字媒体艺术 产品设计",
    "体育学院": "社会体育指导与管理 休闲体育 运动训练",
    "国际教育学院": "国际商务 国际物流 跨境电子商务",
}


def campus_year():
    today = datetime.now(timezone(timedelta(hours=8)))
    return today.year - (today.month < 9)


def directory(db):
    def unit(kind, name, parent=None):
        args = kind, name, parent
        db.execute("INSERT OR IGNORE INTO units(kind,name,parent_id) VALUES(?,?,?)", args)
        return db.execute("SELECT id FROM units WHERE kind=? AND name=? AND parent_id IS ?", args).fetchone()[0]

    year = campus_year()
    for college, names in PROGRAMS.items():
        root = unit("college", college)
        for name in names.split():
            major = unit("major", name, root)
            for entry in range(year - 3, year + 1):
                grade = unit("grade", str(entry), major)
                for num in (1, 2):
                    unit("class", f"{name}{num}班", grade)

SURNAMES = "林郑唐陆沈黄陈潘秦许梁钟顾吴温叶刘杨何王李周马邓方罗田张许徐"
GIVEN = "予安 清越 书言 沐阳 若晴 知夏 怀远 星野 诗涵 雨桐 念初 航宇 子墨 晓彤 映月 嘉树 思远 静怡 明泽 一诺".split()


def portrait(index):
    folder = Path(current_app.config["MEDIA_ROOT"])
    folder.mkdir(parents=True, exist_ok=True)
    key = f"portrait-{index}.png"
    image = Image.new("RGB", (120, 120), ("#dbeafe","#cffafe","#fef3c7","#ede9fe","#d1fae5")[index % 5])
    draw = ImageDraw.Draw(image)
    ink = ("#1e40af","#0e7490","#92400e","#6d28d9","#047857")[index % 5]
    draw.ellipse((38,21,82,65),fill=ink)
    draw.rounded_rectangle((15,71,105,148),36,fill=ink)
    if (folder / key).exists():
        key = f'portrait-{token_urlsafe(12)}.png'
    with (folder / key).open("wb") as stream:
        image.save(stream, format="PNG")
    return key


def people(db):
    departments = [r[0] for r in db.execute("SELECT name FROM units WHERE kind='department' ORDER BY id")]
    programs = [(c,m) for c,names in PROGRAMS.items() for m in names.split()]
    year = campus_year()
    # 新增的名单样本没有共享可登录口令，需由管理员为指定账号重置。
    digest = generate_password_hash(token_urlsafe(32))
    for index in range(254):
        student = index < 234
        n = index + 1 if student else index - 233
        role = "student" if student else "admin"
        account = f"{role}{n:02}"
        name = SURNAMES[index % 29] + GIVEN[index % 20]
        row = db.execute("SELECT * FROM users WHERE account=?", (account,)).fetchone()
        if not row:
            uid = db.execute("INSERT INTO users(name,account,role,password_hash) VALUES(?,?,?,?)",
                             (name,account,role,digest)).lastrowid
            row = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        elif row["role"] != role or n > (32 if student else 2):
            raise ValueError(f"演示标识与已有用户冲突 {account}")
        fields = dict(email=f"{account}@example.org",mobile=f"1390000{index+1000:04}",
                      gender="女" if index%2 else "男")
        if student:
            college, major = programs[index % len(programs)]
            entry = year - ((index // len(programs) + index) % 4)
            fields.update(college=college,major=major,entry_year=entry,
                          class_name=f"{major}{1+index//len(programs)%2}班",
                          student_no=f"{entry}10{n:04}", intro=f"{major}专业，喜欢"+("志愿服务","阅读与摄影","校园体育","科技创新")[n%4]+"。")
        else:
            department = (departments + list(PROGRAMS))[n-1]
            fields.update(department=department,job="活动指导教师" if n>10 else "活动管理员",
                          intro=f"负责{row['department'] or department}的活动组织与协调。")
            if n>10:
                fields["college"] = department
        fields = {k:v for k,v in fields.items() if not row[k]}
        if student and n > 4 and row["name"] == f"同学{n:02}":
            fields["name"] = name
        if not row["avatar_key"]:
            fields["avatar_key"] = portrait(index)
        unique(db, fields, row["id"])
        if fields:
            sets = ",".join(f"{key}=?" for key in fields)
            db.execute(f"UPDATE users SET {sets} WHERE id=?", (*fields.values(),row["id"]))
        reindex(db,row["id"])
