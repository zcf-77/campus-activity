from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from tests.conftest import set_clock
from tests.integration.test_queue_v3 import full, LIST, PREVIEW
from tests.support import client, post, payload, scalar, REG


def parallel(actions):
    gate = Barrier(len(actions))

    def run(action):
        gate.wait(timeout=10)
        return action()

    with ThreadPoolExecutor(max_workers=len(actions)) as pool:
        return list(pool.map(run, actions))


def test_concurrent_release_and_accept(app):
    c, first, second = full(app)
    c2 = client(app, user="S02")
    wid = payload(post(first, LIST))["id"]
    payload(post(second, LIST))
    withdrawal = REG + "/{}/withdraw"
    first_exit = withdrawal.format(scalar(app, "SELECT id FROM registrations WHERE student_id=3"))
    second_exit = withdrawal.format(scalar(app, "SELECT id FROM registrations WHERE student_id=4"))
    results = parallel([lambda: post(c, first_exit), lambda: post(c2, second_exit)])
    for result in results:
        assert payload(result)["remaining"] == 0
    assert scalar(app, "SELECT COUNT(*) FROM waitlist WHERE state='held'") == 2
    assert scalar(app, "SELECT COUNT(*) FROM notifications WHERE event_key LIKE 'queue.hold:%'") == 2
    token = payload(post(first, PREVIEW, {"wait_id": wid}))["preview_token"]
    path = f"{LIST}/{wid}/confirm"
    another = client(app, user="S31")
    results = parallel([lambda: post(first, path, {"preview_token":token}),
                        lambda: post(another, path, {"preview_token":token})])
    assert sorted(r.status_code for r in results) == [200, 201]
    assert len({r.json["data"]["registration_id"] for r in results}) == 1
    assert scalar(app, "SELECT COUNT(*) FROM registrations WHERE withdrawn_at IS NULL") == 29
    set_clock(app, "26 11:15:00")
    parallel([lambda: first.get(LIST+"/me"), lambda: second.get(LIST+"/me")])
    assert scalar(app, "SELECT COUNT(*) FROM waitlist WHERE state='expired'") == 1
    assert scalar(app, "SELECT COUNT(*) FROM notifications WHERE event_key LIKE 'queue.close:%'") == 1
