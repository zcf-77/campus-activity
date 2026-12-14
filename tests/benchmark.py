"""阶段九 Q175～Q180。python -m tests.benchmark，使用一次性测试库与本机随机端口。"""
from contextlib import ExitStack, closing
from http.client import HTTPConnection
from importlib.metadata import version
from io import BytesIO
import json
import logging
from pathlib import Path
import platform
import sqlite3
from tempfile import TemporaryDirectory
from threading import Thread
from time import perf_counter_ns
from uuid import uuid4

from openpyxl import Workbook
from werkzeug.serving import make_server
from werkzeug.test import EnvironBuilder

from app import create_app
from app.db import get_db
from app.students.sheet import TITLES
from tests.conftest import add_activity, load_snapshot, set_clock, _participation
from tests.e2e.conftest import edge
from tests.e2e.test_flows import Page
from tests.support import REG, SETTLE, TOKEN, client, payload, post, scalar


def check(value, message):
    if not value:
        raise RuntimeError(message)


def snapshot(app, name):
    load_snapshot(app, "D1" if name == "L" else name)
    with app.app_context(), get_db() as db:
        db.execute("BEGIN")
        db.execute("""UPDATE users SET college=CASE WHEN id<=30 THEN '甲院' ELSE '乙院' END,
                      major=CASE WHEN id BETWEEN 27 AND 30 THEN '乙专业' ELSE '甲专业' END,
                      class_name=CASE WHEN id BETWEEN 19 AND 22 THEN '二班' ELSE '一班' END,
                      entry_year=CASE WHEN id BETWEEN 23 AND 26 THEN 2024 ELSE 2025 END
                      WHERE role='student'""")
        if name == "L":
            add_activity(db, 27)
            _participation(db, 27, range(1, 31))
            add_activity(db, 28)
            add_activity(db, 29, draft=True)
            db.execute("UPDATE activities SET title=title||'培训' WHERE id IN (27,28)")
        elif name == "D4":
            set_clock(app, "26 14:20:00")
            db.execute("DELETE FROM checkins WHERE registration_id=(SELECT id FROM registrations WHERE student_id=30)")
        elif name == "D5":
            db.execute("""UPDATE checkins SET method='manual',reason='已核对现场记录',
                          checked_at='2026-12-26 15:00:00',operator_id=1
                          WHERE registration_id=(SELECT id FROM registrations WHERE student_id=30)""")
        elif name == "D0":
            db.execute("""INSERT INTO users(id,account,name,role,password_hash)
                          SELECT 104,'admin04','校级管理员','admin',password_hash FROM users WHERE id=1""")
            db.executemany("INSERT INTO grants(user_id,capability,valid_from) VALUES(104,?,'2026-01-01')",
                           [(cap,) for cap in ("school", "student_manage", "campus_publish")])


def measure(number, limit, operation):
    samples = []
    for index in range(33):
        try:
            duration, outcome = operation()
        except Exception as exc:
            print(f"Q{number} 第 {index+1} 次出错：{str(exc)[:400]}", flush=True)
            raise
        samples.append(duration / 1_000_000)
    p95 = sorted(samples[3:])[28]
    print(json.dumps(dict(case=f"Q{number}", warmup_ms=[round(t, 3) for t in samples[:3]],
                          samples_ms=[round(t, 3) for t in samples[3:]], p95_ms=round(p95, 3),
                          limit_ms=limit, result=outcome, errors=0, passed=p95 <= limit),
                     ensure_ascii=False), flush=True)
    return p95 <= limit


def browser_samples(app, page, cards):
    snapshot(app, "L" if cards else "D4")
    page.login("stu01" if cards else "admin01")
    if not cards:
        check(scalar(app, "SELECT count(*) FROM registrations") == 30 and
              scalar(app, "SELECT count(*) FROM checkins") == 27, "D4 名单或签到数错误")

    def sample():
        page.go("/home" if cards else "/admin/attendance?activity_id=26")
        link = page.find('nav a[href="/activities"]' if cards else '[data-testid="activities-next"]')
        start = perf_counter_ns()
        link.click()
        values = page.wait.until(lambda driver: driver.execute_script("""
          const cards = arguments[0];
          const els = [...document.querySelectorAll(cards ? 'a.event[data-activity-id]' : '.roster tbody tr')];
          if (els.length !== (cards ? 3 : 10) || els.some(e => !e.checkVisibility({visibilityProperty:true}))) return null;
          if (cards && els.some(e => !e.href || getComputedStyle(e).pointerEvents === 'none')) return null;
          return els.map(e => cards ? e.dataset.activityId : e.innerText);
        """, cards))
        duration = perf_counter_ns() - start
        if cards:
            check(sorted(values) == ["26", "27", "28"] and "阅读沙龙" not in page.find("body").text,
                  f"活动列表含非公开或缺失记录 {values}")
            return duration, "3 张公开活动卡片可操作，未出现草稿"
        check("page=2" in page.driver.current_url and len(set(values)) == 10
              and sum("已签到" in row for row in values) == 7, "翻页内容或数量错误")
        return duration, "第 2 页 10 条，报名 30 人、到场 27 人"

    passed = measure(175 if cards else 176, 2000, sample)
    page.logout()
    return passed


def spreadsheet():
    book = Workbook()
    book.active.append(TITLES)
    for i in range(500):
        book.active.append([f"202600{i:04}", f"同学{i}", "甲院", "甲专业", "一班", "2025"])
    stream = BytesIO()
    book.save(stream)
    return stream.getvalue()


def send(port, c, path, data, status=200, upload=False):
    cookie = c.get_cookie(c.application.config["SESSION_COOKIE_NAME"])
    with closing(EnvironBuilder(path, method="POST", **({"data": data} if upload else {"json": data}))) as builder:
        env = builder.get_environ()
        body = env["wsgi.input"].read()
    headers = {"Content-Type": env["CONTENT_TYPE"], "Cookie": f"{cookie.key}={cookie.value}",
               "X-CSRF-Token": TOKEN, "Idempotency-Key": uuid4().hex}
    connection = HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        start = perf_counter_ns()
        connection.request("POST", path, body=body, headers=headers)
        response = connection.getresponse()
        raw = response.read()
        elapsed = perf_counter_ns() - start
    finally:
        connection.close()
    check(response.status == status, f"{path} HTTP {response.status} {raw.decode('utf8', 'replace')[:300]}")
    result = json.loads(raw)
    check(result["code"] == "OK", result["message"])
    return elapsed, result["data"]


def api_samples(app, port):
    raw = spreadsheet()

    def register():
        snapshot(app, "D1")
        c = client(app)
        preview = payload(post(c, "/api/activities/26/registration-preview"))
        elapsed, result = send(port, c, REG, {"preview_token":preview["preview_token"]}, 201)
        check(not result["replayed"] and result["remaining"] == 11
              and scalar(app, "SELECT count(*) FROM registrations WHERE activity_id=26") == 19
              and scalar(app, "SELECT count(*) FROM registrations WHERE student_id=3") == 1, "首次报名失败")
        return elapsed, "首次报名成功，剩余 11 席"

    def settle():
        snapshot(app, "D5")
        c = client(app, user="M1")
        preview = payload(c.get(SETTLE))
        check(preview["manual"] == 1 and preview["onsite"] == 27, "D5 现场与补签不符")
        elapsed, result = send(port, c, SETTLE, {"preview_token":preview["preview_token"]})
        check(not result["replayed"] and scalar(app, "SELECT count(*) FROM point_records") == 28 and
              scalar(app, "SELECT sum(amount) FROM point_records") == 56, "结算错误")
        return elapsed, "28 笔共 56 分"

    def notify():
        snapshot(app, "D4")
        c = client(app, user="M1")
        path = "/api/admin/notices"
        data = dict(kind="activity", title="现场安排", body="请提前到场", activity_id=26, scope="all")
        data["preview_token"] = payload(post(c, path+"/preview", data))["preview_token"]
        elapsed, result = send(port, c, path, data, 201)
        check(scalar(app, "SELECT count(*) FROM recipients WHERE notice_id=?", (result["notice_id"],)) == 30
              and scalar(app, "SELECT count(DISTINCT user_id) FROM recipients") == 30, "收件人重复或漏发")
        return elapsed, "30 人收件，无重复"

    def upload():
        snapshot(app, "D0")
        c = client(app, user="M104")
        before = scalar(app, "SELECT count(*) FROM users")
        elapsed, result = send(port, c, "/api/admin/students/import-preview",
                               {"file":(BytesIO(raw), "students.xlsx")}, upload=True)
        check(result["count"] == len(result["items"]) == 500 and
              scalar(app, "SELECT count(*) FROM users") == before, "预览数量或账号数异常")
        return elapsed, "预览 500 行，未新增账号"

    return [measure(n, target, fn) for n, target, fn in
            ((177, 1000, register), (178, 2000, settle), (179, 2000, notify), (180, 5000, upload))]


def main():
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with TemporaryDirectory(prefix="campus-bench-") as folder, ExitStack() as cleanup:
        db = Path(folder, "test.db").resolve()
        app = create_app("test", {"DATABASE":str(db), "FIXTURE_DB":db, "DEMO_INBOX":True,
                                  "CLOCK":lambda:"2026-12-26 10:00:00"})
        server = make_server("127.0.0.1", 0, app, threaded=True)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cleanup.callback(server.server_close)
        cleanup.callback(thread.join)
        cleanup.callback(server.shutdown)
        driver = edge()
        cleanup.callback(driver.quit)
        print(json.dumps(dict(os=platform.platform(), processor=platform.processor(),
                              python=platform.python_version(), sqlite=sqlite3.sqlite_version,
                              flask=version("flask"), selenium=version("selenium"),
                              edge=driver.capabilities["browserVersion"], port=server.server_port)), flush=True)
        page = Page(driver, f"http://127.0.0.1:{server.server_port}")
        passed = [browser_samples(app, page, cards) for cards in (True, False)]
        passed.extend(api_samples(app, server.server_port))
        if not all(passed):
            raise SystemExit("性能阈值未通过")


if __name__ == "__main__":
    main()
