import pytest

from frictionless import Field

# General


@pytest.mark.parametrize(
    "format, source, target",
    [
        ("default", 2000, 2000),
        ("default", "2000", 2000),
        ("default", -2000, None),
        ("default", 20000, None),
        ("default", "3.14", None),
        ("default", "", None),
    ],
)
def test_year_read_cell(format, source, target):
    field = Field.from_descriptor({"name": "name", "type": "year", "format": format})
    cell, notes = field.read_cell(source)
    assert cell == target


@pytest.mark.parametrize("source", [True, False])
def test_year_read_cell_rejects_booleans(source):
    field = Field.from_descriptor({"name": "year", "type": "year"})
    cell, notes = field.read_cell(source)
    assert cell is None
    assert notes is not None


@pytest.mark.parametrize("source", [0, 1, 9999, "0000", "0001", "9999"])
def test_year_read_cell_preserves_integer_boundaries(source):
    field = Field.from_descriptor({"name": "year", "type": "year"})
    cell, notes = field.read_cell(source)
    assert cell == int(source)
    assert notes is None
