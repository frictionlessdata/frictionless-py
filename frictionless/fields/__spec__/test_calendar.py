from datetime import date, datetime

import pytest

from frictionless import Field


@pytest.mark.parametrize(
    "field_type, text",
    [
        ("year", "0000"),
        ("year", "0001"),
        ("year", "0999"),
        ("year", "1000"),
        ("yearmonth", "0007-02"),
        ("date", "0001-01-02"),
        ("datetime", "0001-01-02T03:04:05"),
        ("datetime", "0123-01-02T03:04:05Z"),
        ("datetime", "0999-01-02T03:04:05+0530"),
    ],
)
def test_calendar_write_cell_round_trip(field_type, text):
    field = Field.from_descriptor({"name": "when", "type": field_type})
    value, notes = field.read_cell(text)
    assert notes is None
    written, notes = field.write_cell(value)
    assert notes is None
    assert written == text
    assert field.read_cell(written) == (value, None)


@pytest.mark.parametrize(
    "field_type, value, pattern",
    [
        ("date", date(1, 1, 2), "%d/%m/%Y"),
        ("datetime", datetime(1, 1, 2, 3, 4, 5), "%Y/%m/%d %H:%M"),
    ],
)
def test_calendar_write_cell_custom_format(field_type, value, pattern):
    field = Field.from_descriptor({"name": "when", "type": field_type, "format": pattern})
    assert field.write_cell(value) == (value.strftime(pattern), None)
