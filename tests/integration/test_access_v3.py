from app.db import get_db
from app.auth.repository import profile
from tests.support import client


def test_time_scoped_grants(app):
    client(app, "D0")
    with app.app_context():
        db = get_db()
        db.execute("""INSERT INTO grants(user_id,capability,scope,valid_from,valid_to)
                      VALUES(1,'college','甲院','2026-01-01','2027-01-01')""")
        assert 'college' in profile(1)['grants']
        assert 'college' not in profile(2)['grants']
        db.execute("UPDATE grants SET revoked_at='2026-12-24'")
        assert 'college' not in profile(1)['grants']
