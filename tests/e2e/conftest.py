"""Edge UI 测试使用临时库和独立的本机服务线程。"""
import os
import threading
from datetime import datetime
from pathlib import Path

import pytest
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.edge.service import Service
from werkzeug.serving import make_server

from tests.conftest import load_snapshot


@pytest.fixture
def live(app):
    host, port = app.config["HOST"], app.config["PORT"]
    assert (host, port) == ("127.0.0.1", 5001)
    server = make_server(host, port, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def edge():
    options = webdriver.EdgeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1440,1000")
    options.add_argument("--disable-background-networking")
    options.add_argument("--no-first-run")
    options.add_argument("--no-proxy-server")
    options.add_experimental_option("prefs", {"credentials_enable_service": False,
                                             "profile.password_manager_enabled": False})
    os.environ.setdefault("SE_AVOID_STATS", "true")
    driver = webdriver.Edge(service=Service(os.getenv("EDGE_DRIVER")), options=options)
    driver.set_page_load_timeout(20)
    driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",
                           dict(width=1440, height=900, deviceScaleFactor=1, mobile=False))
    return driver


@pytest.fixture(scope="session")
def browser():
    driver = edge()
    try:
        yield driver
    finally:
        driver.quit()


def reset_login(browser, origin):
    # 端口不同的本机测试服务仍共享 Cookie，先清除旧会话再访问登录页。
    browser.execute_cdp_cmd("Network.clearBrowserCookies", {})
    try:
        browser.get(origin + "/login")
        WebDriverWait(browser, 6, poll_frequency=.1).until(lambda driver: driver.execute_script("""
            if (location.origin !== arguments[0] || location.pathname !== "/login" ||
                document.readyState !== "complete" || !document.querySelector("[name=account]")) {
              return false;
            }
            sessionStorage.clear();
            localStorage.clear();
            return true;
        """, origin))
    except WebDriverException as exc:
        exc.add_note(f"登录页准备失败，预期 {origin}/login，当前 {browser.current_url}")
        evidence = Path(os.environ.get("CAMPUS_EVIDENCE", "evidence"))
        evidence.mkdir(parents=True, exist_ok=True)
        browser.save_screenshot(str(evidence / datetime.now().strftime("login-%Y%m%d-%H%M%S-%f.png")))
        raise


@pytest.fixture
def scene(app, browser, live, request):
    case = request.node.callspec.params["case"]
    load_snapshot(app, case["precondition"])
    reset_login(browser, live)
    yield browser, live
    if getattr(request.node, "failed", False):
        evidence = Path(os.environ.get("CAMPUS_EVIDENCE", "evidence")) / datetime.now().strftime("%Y%m%d-%H%M%S")
        evidence.mkdir(parents=True, exist_ok=True)
        browser.execute_script("""
          for(const el of document.querySelectorAll('input,output')) el.style.visibility='hidden';
        """)
        browser.save_screenshot(str(evidence / (case["case_id"] + ".png")))
    first, *extra = browser.window_handles
    for handle in extra:
        browser.switch_to.window(handle)
        browser.close()
    browser.switch_to.window(first)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    report = (yield).get_result()
    if report.when == "call":
        item.failed = report.failed
