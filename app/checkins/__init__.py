from flask import Blueprint

bp = Blueprint("checkins", __name__)

from . import exports, routes  # noqa: E402, F401
