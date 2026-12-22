import pytest

from frictionless import Field

# General


@pytest.mark.parametrize(
    "format, source, target",
    [
        ("default", [2000, 10], (2000, 10)),
        ("default", (2000, 10), (2000, 10)),
        ("default", "2000-10", (2000, 10)),
        ("default", (2000, 10, 20), None),
        ("default", "2000-13-20", None),
        ("default", "2000-13", None),
        ("default", "2000-0", None),
        ("default", "13", None),
        ("default", -10, None),
        ("default", 20, None),
        ("default", "3.14", None),
        ("default", "", None),
        ("any", "2000-10", (2000, 10)),
        ("%m.%Y", "03.2026", (2026, 3)),
        ("%m.%Y", "13.2026", None),
        ("%m.%Y", "2026-03", None),
        ("%Y/%m", "2026/03", (2026, 3)),
    ],
)
def test_yearmonth_read_cell(format, source, target):
    field = Field.from_descriptor({"name": "name", "type": "yearmonth", "format": format})
    cell, notes = field.read_cell(source)
    assert cell == target


@pytest.mark.parametrize(
    "format, expected",
    [("default", "2026-03"), ("any", "2026-03"), ("%m.%Y", "03.2026")],
)
def test_yearmonth_write_cell_round_trip(format, expected):
    field = Field.from_descriptor({"name": "name", "type": "yearmonth", "format": format})
    cell, _ = field.read_cell([2026, 3])
    text, notes = field.write_cell(cell)
    assert notes is None
    assert text == expected
    assert field.read_cell(text) == (cell, None)
