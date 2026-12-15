"""只为新建的课程演示库和显式选择的旧演示库补充虚构资料。"""
from datetime import datetime, timedelta, timezone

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
