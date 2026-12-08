"""本机交互与写操作采样。统计时排除准备数据、登录及事后核账。"""
import csv
import os
from pathlib import Path
from statistics import median
from time import perf_counter

import pytest
from selenium.webdriver.common.by import By

from app import create_app
from tests.conftest import load_snapshot
from tests.e2e.test_flows import Page
from tests.support import REG, SETTLE, client, payload, post, scalar


def measure(key, action, limit):
    evidence = Path(os.environ.get("CAMPUS_EVIDENCE", "evidence")) / "performance"
    evidence.mkdir(parents=True, exist_ok=True)
    samples = []
    with (evidence / f"{key}.csv").open("w", encoding="utf8", newline="") as f:
        out = csv.writer(f)
        out.writerow(["trial", "warmup", "ms", "result"])
        for n in range(33):
            try:
                ms = action() * 1000
            except Exception:
                out.writerow([n+1, n < 3, "", "failed"])
                raise
            out.writerow([n+1, n < 3, round(ms, 3), "ok"])
            if n >= 3:
                samples.append(ms)
    p95 = sorted(samples)[28]
    print(f"{key} median={median(samples):.1f}ms p95={p95:.1f}ms max={max(samples):.1f}ms")
    assert p95 <= limit


@pytest.mark.parametrize("key", ["B01", "B02"])
def test_browser_timing(key, app, browser, live):
    catalog = key == "B01"
    load_snapshot(app, "L" if catalog else "D4")
    p = Page(browser, live)
    p.go("/")
    browser.delete_all_cookies()
    p.login("stu01" if catalog else "admin01")

    def trial():
        if not catalog:
            p.go("/admin/activities/26?tab=roster")
            next_page = p.field("activities-next")
        start = perf_counter()
        if catalog:
            p.go("/activities")
            p.find(".event")
        else:
            next_page.click()
            p.find(".roster tbody tr")
        rows = browser.find_elements(By.CSS_SELECTOR, ".event" if catalog else ".roster tbody tr")
        assert all(row.is_displayed() and row.is_enabled() for row in rows)
        duration = perf_counter() - start
        assert len(rows) == (4 if catalog else 10)
        if not catalog:
            summary = p.find(".summary").text
            assert "30 / 30" in summary and "28" in summary
        return duration

    measure(key, trial, 2000)


@pytest.mark.parametrize("key", ["B03", "B04"])
def test_write_timing(key, app):
    registration = key == "B03"

    def trial():
        c = client(app, "D1" if registration else "D5", "S01" if registration else "M1")
        start = perf_counter()
        response = post(c, REG if registration else SETTLE)
        response.get_data()
        duration = perf_counter() - start
        data = payload(response, 201 if registration else 200)
        assert data["replayed"] is False
        if registration:
            assert data["remaining"] == 11
            assert scalar(app, "SELECT count(*) FROM registrations") == 19
        else:
            assert data["total"] == 56 and data["count"] == 28
            assert scalar(app, "SELECT sum(amount) FROM point_records") == 56
            assert scalar(app, "SELECT count(*) FROM point_records") == 28
        return duration

    measure(key, trial, 1000 if registration else 2000)


@pytest.mark.parametrize("bad", [{"PORT": 5000}, {"MODE": "demo"}, {"DATABASE": "demo.db"}])
def test_B05_block_demo(tmp_path, bad):
    options = {"DATABASE": str(tmp_path / "test.db"), **bad}
    if "DATABASE" in bad:
        options["DATABASE"] = str(tmp_path / bad["DATABASE"])
    with pytest.raises(ValueError):
        create_app("test", options)
    assert not list(tmp_path.iterdir())


def test_B06_notice_timing(app):
    data = dict(kind="activity", title="志愿服务培训", body="请提前到场", activity_id=26, scope="all")
    path = "/api/admin/notices"

    def trial():
        c = client(app, "D4", "M1")
        preview = payload(post(c, path+"/preview", data))
        assert preview["count"] == 30
        start = perf_counter()
        result = post(c, path, {**data, "preview_token": preview["preview_token"]})
        result.get_data()
        duration = perf_counter() - start
        assert payload(result, 201)["count"] == 30
        assert scalar(app, "SELECT COUNT(DISTINCT user_id) FROM recipients") == 30
        assert scalar(app, "SELECT COUNT(*) FROM recipients") == 30
        return duration

    measure("B06", trial, 2000)


def test_B07_import_preview_timing(app):
    from io import BytesIO
    from uuid import uuid4

    from openpyxl import Workbook

    from app.db import get_db
    from app.students.sheet import TITLES
    from tests.support import TOKEN

    book = Workbook()
    book.active.append(TITLES)
    for n in range(500):
        book.active.append([f"{n:06d}", f"学生{n}", "工学院", "软件工程", "一班"])
    raw = BytesIO()
    book.save(raw)
    content = raw.getvalue()
    book.close()

    def trial():
        c = client(app, "D0", "M1")
        with app.app_context(), get_db() as db:
            db.execute("""INSERT INTO admin_grants(admin_id,permission,granted_at)
                          VALUES(1,'student_manage','2026-12-24 08:00:00')""")
        before = scalar(app, "SELECT count(*) FROM users")
        data = {"file": (BytesIO(content), "students.xlsx")}
        headers = {"X-CSRF-Token": TOKEN, "Idempotency-Key": uuid4().hex}
        start = perf_counter()
        result = c.post("/api/admin/students/import-preview", data=data, headers=headers)
        result.get_data()
        duration = perf_counter() - start
        assert payload(result)["count"] == 500
        assert scalar(app, "SELECT count(*) FROM users") == before
        return duration

    measure("B07", trial, 5000)
