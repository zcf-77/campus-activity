from tests.support import client, payload, post
from tests.integration.test_notices_v2 import DATA, ROOT


def test_publicity(app):
    c = client(app, "D1", "M1")
    target = dict(DATA, scope="promo")
    state = payload(post(c, ROOT+"/preview", target))
    assert state["count"] == 14
    result = payload(post(c, ROOT, dict(target, preview_token=state["preview_token"])), 201)
    assert result["count"] == 14
    assert payload(post(c, ROOT+"/audience", dict(DATA, scope="present")))["count"] == 0
