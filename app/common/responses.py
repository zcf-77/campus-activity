import sqlite3

from flask import current_app, g, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from .errors import BusinessError


def ok(data, message="", status=200):
    return jsonify(code="OK", message=message, data=data, errors={}), status


def failure(error):
    if isinstance(error, HTTPException):
        code = {400: "REQ01", 405: "REQ02", 413: "FILE01" if request.mimetype == "multipart/form-data" else "REQ01", 415: "REQ03"}.get(error.code, "RES01")
        error = BusinessError(code)
    if not isinstance(error, BusinessError):
        code = "SYS01" if isinstance(error, sqlite3.OperationalError) else "SYS03"
        current_app.logger.error("%s %s %s %s", g.request_id, request.endpoint,
                                 code, type(error).__name__)
        error = BusinessError(code)
    current_app.logger.info("%s %s %s", g.request_id, request.endpoint, error.code)
    if request.path.startswith("/api/"):
        return jsonify(code=error.code, message=error.message, data=None,
                       errors=error.errors), error.status
    return render_template("error.html", error=error.message), error.status
