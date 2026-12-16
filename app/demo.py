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
            fields["unit_type"] = "college" if (row["department"] or department) in PROGRAMS else "department"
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


def scenes(db):
    from .common import clock, v2
    from .points import repository

    topics = (
        "敬老助学 校园导览 图书整理 河岸清洁 社区科普 爱心义卖",
        "数智金融 法律与生活 设计思维 语言与文化 开源技术 产业观察",
        "羽毛球 书法 手工陶艺 国画 合唱 话剧",
        "乡村走访 城市记忆 非遗传承 社区调研 博物馆参访 企业参观",
        "创意路演 原型设计 商业策划 机器人 低碳校园 数据可视化",
        "就业指导 朋辈交流 阅读分享 安全教育 学业规划 心理成长",
    )
    names = [(topic + suffix, cat) for cat, group, suffix in
             zip(v2.CATEGORIES, topics, ("志愿行动","专题讲座","体验课","实践日","工作坊","交流会"))
             for topic in group.split()]
    students = [db.execute("SELECT id FROM users WHERE account=?", (f"student{i:02}",)).fetchone()[0]
                for i in range(1,235)]
    now = datetime.fromisoformat(clock.now())
    for i, (title, cat) in enumerate(names):
        owner = 1 if i%3 or i in (23,24,27) else 2
        start = now + timedelta(days=i-24, minutes=-10)
        if i == 23:
            start = now - timedelta(hours=4)
        if i == 22:
            start = now - timedelta(hours=28)
        def at(minutes):
            return str(start + timedelta(minutes=minutes))
        settled, cancelled = i < 22, i == 30
        points = i%3+1
        size = 18 if i==27 else 35
        place = ("学生活动中心","综合楼 A301","体育馆","东门集合","创新实验室","图书馆报告厅")[i//6]
        aid = db.execute("""INSERT INTO activities(owner_id,creator_id,title,category,organizer,
            location,description,capacity,points,reg_start,reg_end,start_at,end_at,checkin_start,
            checkin_end,checkin_code,published_at,wait_enabled,status,cancelled_at,cancel_reason)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (owner,owner,title,cat,"校团委",place,f"参加{title}，请携带校园卡，提前十分钟到达{place}。",
             size,points,at(-20160),at(-30),at(0),at(120),at(0),at(30),
             None if cancelled else str(632500+i),at(-20200),1,"cancelled" if cancelled else "published",
             at(-9000) if cancelled else None,"场地维护" if cancelled else None)).lastrowid
        members = [students[(i*17+j)%len(students)] for j in range(18)]
        if students[0] not in members and i in (21,22,23,24,25,30):
            members[0] = students[0]
        for j, uid in enumerate(members):
            rid = db.execute("INSERT INTO registrations(activity_id,student_id,registered_at) VALUES(?,?,?)",
                             (aid,uid,at(-18000+j))).lastrowid
            if i<=23 and 0 < j <=16:
                db.execute("INSERT INTO checkins(registration_id,checked_at) VALUES(?,?)",
                                 (rid,at(j)))
            if i==23 and j==17:
                tid = db.execute("""INSERT INTO tickets(kind,applicant_id,activity_id,registration_id,reason,submitted_at)
                                    VALUES('makeup',?,?,?,'现场网络中断，请核对签到表。',?)""",
                                 (uid,aid,rid,at(180))).lastrowid
                db.execute("""INSERT INTO ticket_events(ticket_id,actor_id,action,to_state,created_at)
                              VALUES(?,?,'submit','pending',?)""",(tid,uid,at(180)))
        if i==27:
            db.execute("INSERT INTO waitlist(activity_id,student_id,joined_at,state) VALUES(?,?,?,'waiting')",
                       (aid,students[0],at(-9500)))
        if settled:
            roster = repository.members(db,aid,False)
            for row in roster:
                row.pop("student_id")
            db.execute("""INSERT INTO settlements(activity_id,operator_id,settled_at,source_version,
                          roster_digest,count,points,total) VALUES(?,?,?,1,?,?,?,?)""",
                       (aid,owner,at(1570),v2.digest(roster),len(roster),points,len(roster)*points))
            for member in roster:
                repository.credit(db,member["checkin_id"],points,at(1570))
            db.execute("UPDATE activities SET status='settled',settled_by=?,settled_at=? WHERE id=?",
                       (owner,at(1570),aid))
        notice = db.execute("""INSERT INTO notifications(sender_id,activity_id,kind,title,body,scope,sent_at,event_key)
                              VALUES(?,?,'activity',?,?,'全体报名',?,?)""",
                            (owner,aid,title+("取消通知" if cancelled else "参加提醒"),
                             "场地维护，活动取消。" if cancelled else f"请携带校园卡，提前十分钟到达{place}。",
                             at(-9000 if cancelled else -17000),f"campus:demo:{aid}")).lastrowid
        db.executemany("INSERT INTO recipients(notice_id,user_id) VALUES(?,?)",[(notice,u) for u in members])
