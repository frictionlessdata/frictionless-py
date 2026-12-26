from datetime import time

import pytest
from dateutil import tz

from frictionless import Field

# General


@pytest.mark.parametrize(
    "format, source, target",
    [
        ("default", time(6), time(6)),
        ("default", "06:00:00", time(6)),
        ("default", "06:00:00Z", time(6, tzinfo=tz.tzutc())),
        ("default", "06:00:00+01:00", time(6, tzinfo=tz.tzoffset("BST", 3600))),
        ("default", "06:00:00+1:00", None),
        ("default", "09:00", None),
        ("default", "3 am", None),
        ("default", "3.00", None),
        ("default", "invalid", None),
        ("default", True, None),
        ("default", "", None),
        ("any", time(6), time(6)),
        ("any", "06:00:00", time(6)),
        ("any", "06:00:00Z", time(6, tzinfo=tz.tzutc())),
        ("any", "3:00 am", time(3)),
        ("any", "some night", None),
        ("any", "invalid", None),
        ("any", True, None),
        ("any", "", None),
        ("%H:%M", time(6), time(6)),
        ("%H:%M", "06:00", time(6)),
        ("%M:%H", "06:50", None),
        ("%H:%M", "3:00 am", None),
        ("%H:%M", "some night", None),
        ("%H:%M", "invalid", None),
        ("%H:%M", True, None),
        ("%H:%M", "", None),
        ("invalid", "", None),
        # Deprecated
        ("fmt:%H:%M", time(6), time(6)),
        ("fmt:%H:%M", "06:00", time(6)),
        ("fmt:%M:%H", "06:50", None),
        ("fmt:%H:%M", "3:00 am", None),
        ("fmt:%H:%M", "some night", None),
        ("fmt:%H:%M", "invalid", None),
        ("fmt:%H:%M", True, None),
        ("fmt:%H:%M", "", None),
    ],
)
def test_time_read_cell(format, source, target, recwarn):
    field = Field.from_descriptor({"name": "name", "type": "time", "format": format})
    cell, notes = field.read_cell(source)
    assert cell == target
    if not format.startswith("fmt:"):
        assert recwarn.list == []


@pytest.mark.parametrize(
    "value, expected",
    [
        (time(6, 30, 15), "06:30:15"),
        (time(6, 30, 15, 1), "06:30:15.000001"),
        (time(6, 30, 15, 999999, tz.tzutc()), "06:30:15.999999Z"),
        (
            time(6, 30, 15, 123456, tz.tzoffset(None, 3600)),
            "06:30:15.123456+0100",
        ),
    ],
)
def test_time_write_round_trip(value, expected):
    field = Field.from_descriptor({"name": "name", "type": "time"})
    written, _ = field.write_cell(value)
    assert written == expected
    assert field.read_cell(written)[0] == value


def test_time_write_explicit_seconds():
    field = Field.from_descriptor(
        {"name": "name", "type": "time", "format": "%H:%M:%S"}
    )
    written, _ = field.write_cell(time(6, 30, 15, 1))
    assert written == "06:30:15"
