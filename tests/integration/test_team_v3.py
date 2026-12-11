from tests.support import client, payload, post, scalar, page


def test_transfer_reassigns_and_revokes(app):
    first = client(app, "D1", "M1")
    next_user = client(app, user="M2")
    url = "/api/admin/activities/26"
    assert "发起交接" in page(first, "/admin/activities/26?tab=team")
    payload(post(first,url+"/collaborators", {"user_id":2,"task":"roster"}))
    assert "协作" in page(next_user, "/admin")
    t = payload(post(first,url+"/transfers",{"receiver_id":2,"reason":"轮岗"}))
    assert "确认接手" in page(next_user,"/admin")
    endpoint = f"/api/admin/transfers/{t['transfer_id']}/decision"
    payload(post(first, endpoint, {"action":"accept"}),404,"RES01")
    payload(post(next_user,endpoint,{"action":"accept"}))
    assert first.get("/admin/activities/26").status_code == 404
    assert "协作与交接" in page(next_user, "/admin/activities/26")
    assert scalar(app,"SELECT COUNT(*) FROM collaborators") == 0
    assert scalar(app,"SELECT COUNT(*) FROM registrations") == 18
