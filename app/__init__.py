from uuid import uuid4

from flask import Flask, g, request

from config import configuration
from . import accounts, activities, auth, checkins, db, inbox, notices, home, students, profile, points, registrations
from .common import clock, csrf, responses, v2
from .common.access import login_required
from .common.errors import BusinessError


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise BusinessError("REQ01")
    return data


def prepare():
    g.request_id = uuid4().hex
    g.user = None
    if request.mimetype != "multipart/form-data":
        from flask import current_app
        request.max_content_length = current_app.config["BODY_LIMIT"]
    if request.routing_exception or request.endpoint == "static":
        return
    if request.method == 'GET' and request.blueprint in ('activities','registrations','home'):
        from .registrations.queue import scan
        scan()
    if (result := auth.load_user()) is not None:
        return result
    if (not g.user and not request.endpoint.startswith("accounts.public_")
            and request.endpoint not in {"auth.index", "auth.login", "auth.login_json", "auth.choose"}):
        return login_required()
    if not 1 <= request.view_args.get("id", 1) <= 2**63 - 1:
        raise BusinessError("RES01")
    if any(len(request.args.getlist(k)) != 1 for k in request.args):
        raise BusinessError("REQ01")
    if request.method in {"POST", "PATCH", "DELETE", "PUT"}:
        if request.mimetype == "multipart/form-data":
            if (request.form.keys() & request.files.keys() or any(len(d.getlist(k)) != 1
                    for d in (request.form, request.files) for k in d)):
                raise BusinessError("REQ01")
        elif request.path.startswith("/api/"):
            if request.mimetype != "application/json":
                raise BusinessError("REQ03")
            if not isinstance(request.get_json(), dict):
                raise BusinessError("REQ01")
        else:
            if request.mimetype != "application/x-www-form-urlencoded":
                raise BusinessError("REQ03")
            if any(len(request.form.getlist(k)) != 1 for k in request.form):
                raise BusinessError("REQ01")
        csrf.validate()


def create_app(mode="demo", overrides=None):
    app = Flask(__name__)
    app.config.update(configuration(mode, overrides))
    app.json.ensure_ascii = False
    app.add_template_global(clock.next_boundary)
    app.add_template_global(v2.phase)
    app.add_template_global(v2.CATEGORIES, "CATEGORIES")

    @app.get("/api/me/receipts/<key>")
    def receipt(key):
        return responses.ok(v2.receipt(key))

    loads = app.json.loads
    app.json.loads = lambda s, **kw: loads(s, object_pairs_hook=_unique, **kw)
    db.init_app(app)
    from app import settings
    app.register_blueprint(settings.bp)
    app.register_blueprint(accounts.bp)
    app.register_blueprint(auth.bp)
    app.register_blueprint(activities.bp)
    app.register_blueprint(registrations.bp)
    app.register_blueprint(checkins.bp)
    app.register_blueprint(profile.bp)
    app.register_blueprint(students.bp)
    app.register_blueprint(home.bp)
    app.register_blueprint(notices.bp)
    app.register_blueprint(inbox.bp)
    app.register_blueprint(points.bp)
    app.before_request(prepare)
    app.register_error_handler(Exception, responses.failure)

    @app.context_processor
    def common():
        return {"user": g.get("user"), "csrf_token": csrf.token()}

    @app.after_request
    def protect(response):
        response.headers["X-Request-ID"] = g.request_id
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    return app
