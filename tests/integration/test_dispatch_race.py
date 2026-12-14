from concurrent.futures import ThreadPoolExecutor

import pytest

from app.db import get_db
from app.inbox import reminders
from app.notices import plans
from tests.conftest import set_clock
from tests.integration.test_notices_v2 import ROOT, DATA
from tests.support import client, payload, post, scalar


@pytest.mark.parametrize("changed", [True,False])
def test_dispatch_snapshot_and_simultaneous_polling(app,changed):
    admin=client(app,"D1","M1")
    request=dict(DATA,planned_at="2026-12-26T11:00")
    preview=payload(post(admin,ROOT+"/preview",request))
    plan=payload(post(admin,ROOT,dict(request,preview_token=preview["preview_token"])))
    if changed:
        with app.app_context():
            get_db().execute("UPDATE registrations SET student_id=3 WHERE student_id=4")
    set_clock(app,"26 11:00:00")

    def poll(_):
        with app.app_context():
            plans.scan()

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(poll,range(3)))
    assert scalar(app,"SELECT state FROM dispatch_plans")==("review" if changed else "sent")
    assert scalar(app,"SELECT count(*) FROM notifications WHERE event_key LIKE 'dispatch:%'")==int(not changed)
    assert scalar(app,"SELECT count(*) FROM recipients")== (1 if changed else 18)
    assert plan["plan_id"] > 0


def test_job_recovery_and_muting(app,monkeypatch):
    client(app,"D1","M1")
    with app.app_context():
        with monkeypatch.context() as m:
            def failure():
                raise RuntimeError("job error")
            m.setattr(plans,"scan",failure)
            with pytest.raises(RuntimeError):
                reminders.scan()
        db=get_db()
        assert db.execute("SELECT state FROM jobs").fetchone()[0]=="failed"
        db.execute("INSERT INTO preferences VALUES(1,'start',0)")
        set_clock(app,"26 14:00:00")
        reminders.scan()
        assert db.execute("SELECT state FROM jobs").fetchone()[0]=="done"
        assert not db.execute("SELECT 1 FROM recipients WHERE user_id=1").fetchone()
        assert db.execute("SELECT count(*) FROM recipients").fetchone()[0]==18
