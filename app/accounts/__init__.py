from flask import Blueprint

bp = Blueprint("accounts", __name__)

from . import enroll, recovery, units, admins, reviews
