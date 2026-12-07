from flask import Blueprint

bp = Blueprint("inbox", __name__, cli_group=None)

from . import reminders, routes  # noqa: E402, F401
