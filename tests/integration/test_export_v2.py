from io import BytesIO

from openpyxl import load_workbook

from tests.support import client, payload, post

URL = "/api/admin/activities/26/"


def test_export_rechecks_list(app):
    c = client(app, "D4", "M1")
    args = {"type": "roster", "state": "present"}
    state = payload(post(c, URL+"export-preview", args))
    assert state["count"] == 28
    member = payload(c.get(URL+"attendance?state=absent"))["members"][0]
    change = dict(registration_id=member["registration_id"], reason="现场核实")
    payload(post(c, URL+"checkins", change))
    payload(post(c, URL+"export", dict(args, preview_token=state["preview_token"])), 409, "REV02")
    fresh = payload(post(c, URL+"export-preview", args))
    file = post(c, URL+"export", dict(args, preview_token=fresh["preview_token"]))
    result = list(load_workbook(BytesIO(file.data)).active.values)
    assert len(result) == 30 and result[0][-1] == "签到时间"
    assert "现场核实" not in str(result) and "021486" not in str(result)
    payload(post(client(app, user="M2"), URL+"export-preview", args), 404, "RES01")
