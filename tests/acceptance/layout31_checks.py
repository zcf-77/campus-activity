"""跨角色浏览器验收。按控件实际边界检查对齐与桌面窗口溢出。"""
from threading import Thread

import pytest
from werkzeug.serving import make_server

from app import create_app
from tests.e2e.conftest import edge
from tests.e2e.test_flows import Page


@pytest.fixture(scope="module")
def portal(tmp_path_factory):
    root = tmp_path_factory.mktemp("layout")
    app = create_app("demo", {"DATABASE":str(root / "demo.db")})
    http = make_server("127.0.0.1", 0, app, threaded=True)
    thread = Thread(target=http.serve_forever, daemon=True)
    thread.start()
    try:
        with edge() as driver:
            yield Page(driver, f"http://127.0.0.1:{http.server_port}")
    finally:
        http.shutdown()
        thread.join()
        http.server_close()


def resize(page, width):
    page.driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",
        dict(width=width, height=850, deviceScaleFactor=1, mobile=False))


@pytest.mark.parametrize("role", ["admin", "student"])
def test_navigation_widths(portal,role):
    page = portal
    driver = page.driver
    driver.delete_all_cookies()
    resize(page,1440)
    admin = role == "admin"
    page.login(role+"01", "Admin519!" if admin else "Student519!")
    paths = ("/admin /admin/statistics /admin/reviews /me/tickets /admin/students /admin/activities "
             "/admin/activities/new /admin/activities/1 /admin/notices /admin/attendance /admin/settlements "
             "/admin/settings /admin/units /admin/admins /admin/profile /admin/messages" if admin else
             "/home /activities /activities/1 /me/registrations /me/tickets /me/messages /me/points /me/profile")
    for path in paths.split():
        resize(page,1440)
        page.go(path)
        assert driver.current_url == page.origin + path
        page.find("main h1")
        if path == "/me/profile":
            page.find("#edit-info").click()
            number = page.find("#edit-profile [name=identifier]")
            assert number.get_attribute("value").isdigit()
            page.find("#edit-profile [type=reset]").click()
            assert number.get_attribute("value") in page.find("#read-info").text
        for width in (1440,1366,1280,1024):
            resize(page,width)
            overflow = driver.execute_script("return document.documentElement.scrollWidth - innerWidth")
            assert overflow <= 1, (path,width,overflow)
            if path in ("/admin/reviews","/me/tickets"):
                assert driver.execute_script("""
                    return [...document.querySelectorAll('.ticket-head select')].every(el=>el.offsetWidth>=110)
                """)
            if width==1440 and path in ("/admin/statistics","/admin/settings","/admin/students",
                                        "/admin/reviews","/me/tickets"):
                rects = driver.execute_script("""
                    const form=document.querySelector("form.stats-filter, form.query-row, form.student-filters, form.credit-filter");
                    return Array.from(form.querySelectorAll("input,select,button,a.btn"))
                      .filter(t=>t.offsetWidth && !t.closest('details'))
                      .map(t=>[t.name||t.textContent.trim(),t.getBoundingClientRect().bottom,t.offsetHeight])
                """)
                assert len(rects)>=2, path
                assert max(x[1] for x in rects)-min(x[1] for x in rects)<=1, (path,rects)
    resize(page,1440)
