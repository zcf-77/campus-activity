from flask import Flask

from config import configuration


def create_app(mode="demo", overrides=None):
    app = Flask(__name__)
    app.config.update(configuration(mode, overrides))
    app.json.ensure_ascii = False
    from . import db
    db.init_app(app)
    return app
