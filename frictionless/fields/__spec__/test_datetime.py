from datetime import datetime

import pytest
from dateutil import tz

from frictionless import Field

# General


@pytest.mark.parametrize(
    "format, source, target",
    [
        ("default", datetime(2014, 1, 1, 6), datetime(2014, 1, 1, 6)),
        ("default", "2014-01-01T06:00:00", datetime(2014, 1, 1, 6)),
        ("default", "2014-01-01T06:00:00Z", datetime(2014, 1, 1, 6, tzinfo=tz.tzutc())),
        (
            "default",
            "2014-01-01T06:00:00+01:00",
            datetime(2014, 1, 1, 6, tzinfo=tz.tzoffset("BST", 3600)),
        ),
        ("default", "2014-01-01T06:00:00+1:00", None),
        ("default", "Mon 1st Jan 2014 9 am", None),
        ("default", "invalid", None),
        ("default", True, None),
        ("default", "", None),
        ("any", datetime(2014, 1, 1, 6), datetime(2014, 1, 1, 6)),
        ("any", "2014-01-01T06:00:00", datetime(2014, 1, 1, 6)),
        ("any", "2014-01-01T06:00:00Z", datetime(2014, 1, 1, 6, tzinfo=tz.tzutc())),
        ("any", "10th Jan 1969 9 am", datetime(1969, 1, 10, 9)),
        ("any", "invalid", None),
        ("any", True, None),
        ("any", "", None),
        (
            "%d/%m/%y %H:%M",
            datetime(2006, 11, 21, 16, 30),
            datetime(2006, 11, 21, 16, 30),
        ),
        ("%d/%m/%y %H:%M", "21/11/06 16:30", datetime(2006, 11, 21, 16, 30)),
        ("%H:%M %d/%m/%y", "21/11/06 16:30", None),
        ("%d/%m/%y %H:%M", "invalid", None),
        ("%d/%m/%y %H:%M", True, None),
        ("%d/%m/%y %H:%M", "", None),
        ("invalid", "21/11/06 16:30", None),
        # Deprecated
        (
            "fmt:%d/%m/%y %H:%M",
            datetime(2006, 11, 21, 16, 30),
            datetime(2006, 11, 21, 16, 30),
        ),
        ("fmt:%d/%m/%y %H:%M", "21/11/06 16:30", datetime(2006, 11, 21, 16, 30)),
        ("fmt:%H:%M %d/%m/%y", "21/11/06 16:30", None),
        ("fmt:%d/%m/%y %H:%M", "invalid", None),
        ("fmt:%d/%m/%y %H:%M", True, None),
        ("fmt:%d/%m/%y %H:%M", "", None),
    ],
)
def test_datetime_read_cell(format, source, target, recwarn):
    field = Field.from_descriptor({"name": "name", "type": "datetime", "format": format})
    cell, notes = field.read_cell(source)
    assert cell == target
    if not format.startswith("fmt:"):
        assert recwarn.list == []


@pytest.mark.parametrize(
    "value, expected",
    [
        (datetime(2014, 1, 1, 6, 30, 15), "2014-01-01T06:30:15"),
        (datetime(2014, 1, 1, 6, 30, 15, 1), "2014-01-01T06:30:15.000001"),
        (datetime(2014, 1, 1, 6, 30, 15, 999999, tz.tzutc()), "2014-01-01T06:30:15.999999Z"),
        (
            datetime(2014, 1, 1, 6, 30, 15, 123456, tz.tzoffset(None, 3600)),
            "2014-01-01T06:30:15.123456+0100",
        ),
    ],
)
def test_datetime_write_round_trip(value, expected):
    field = Field.from_descriptor({"name": "name", "type": "datetime"})
    written, _ = field.write_cell(value)
    assert written == expected
    assert field.read_cell(written)[0] == value


def test_datetime_write_explicit_seconds():
    field = Field.from_descriptor(
        {"name": "name", "type": "datetime", "format": "%Y-%m-%dT%H:%M:%S"}
    )
    written, _ = field.write_cell(datetime(2014, 1, 1, 6, 30, 15, 1))
    assert written == "2014-01-01T06:30:15"
