from flask import Blueprint

bp = Blueprint("activities", __name__)

from . import attendance, routes, settlements  # noqa: E402, F401

from . import revisions  # noqa: E402,F401

from . import reports
