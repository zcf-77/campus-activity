"""活动输入的等价类与边界，逐项只改动一个字段。"""
import pytest

from app.activities.service import validate
from app.common.errors import BusinessError
from tests.support import FORM as BASE

FORM = dict(BASE, organizer="校团委", category="志愿服务")

NOW = "2026-12-24 08:00:00"


def check(changes, code=None, now=NOW):
    if code is None:
        return validate({**FORM, **changes}, now)
    with pytest.raises(BusinessError) as exc:
        validate({**FORM, **changes}, now)
    assert exc.value.code == code


@pytest.mark.parametrize("field,limit", [("title", 100), ("location", 100), ("description", 2000)])
@pytest.mark.parametrize("boundary", ["min", "max", "overflow"])
def test_T13_trimmed_length(field, limit, boundary):
    length = {"min": 1, "max": limit, "overflow": limit + 1}[boundary]
    data = check({field: " " + "测"*length + " "}, "ACT02" if length > limit else None)
    if length <= limit:
        assert data[field] == "测"*length


@pytest.mark.parametrize("start,end", [("reg_start", "reg_end"), ("start_at", "end_at"),
                                       ("checkin_start", "checkin_end")])
@pytest.mark.parametrize("condition", ["equal", "reversed", "invalid"])
def test_T15_invalid_window(start, end, condition):
    value = {"equal": FORM[end], "reversed": "2026-12-27T00:00",
             "invalid": "2026-02-30T14:00"}[condition]
    check({start: value}, "ACT04")


@pytest.mark.parametrize("end,error", [("12:00", "ACT05"), ("14:01", "ACT05"), ("14:00", None)])
def test_T16_registration_end(end, error):
    check({"reg_end": "2026-12-26T"+end, "reg_start": "2026-12-26T12:01" if not error else FORM["reg_start"]}, error, "2026-12-26 12:00:00")


@pytest.mark.parametrize("start,end,error", [("13:59", "14:30", "ACT06"),
                                             ("14:00", "16:01", "ACT06"),
                                             ("14:00", "16:00", None)])
def test_T17_checkin_window(start, end, error):
    check({"checkin_start": "2026-12-26T"+start, "checkin_end": "2026-12-26T"+end}, error)
