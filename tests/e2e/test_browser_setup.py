from tests.e2e.conftest import reset_login


def test_reset_login_from_unrelated_document(browser, live):
    browser.get(live + "/login")
    browser.add_cookie({"name": "previous_session", "value": "old"})
    browser.execute_script("""
        sessionStorage.setItem("loginHint", "old");
        localStorage.setItem("remembered-account", "old");
    """)
    browser.get("data:text/html,<title>Unrelated document</title>")
    reset_login(browser, live)
    assert browser.current_url == live + "/login"
    assert browser.get_cookie("previous_session") is None
    assert browser.execute_script("return !sessionStorage.length && !localStorage.length")
    browser.refresh()
    assert browser.execute_script("return document.querySelector('[name=account]').value") == ""
