from flask import Blueprint

bp = Blueprint("points", __name__)

from . import adjustments, routes  # noqa: E402, F401
