import json
from decimal import Decimal

import pytest

from frictionless import Field

# General


@pytest.mark.parametrize(
    "format, source, target",
    [
        ("default", (180, 90), (180, 90)),
        ("default", [180, 90], (180, 90)),
        ("default", "180,90", (180, 90)),
        ("default", "180, -90", (180, -90)),
        ("default", {"lon": 180, "lat": 90}, None),
        ("default", "181,90", None),
        ("default", "0,91", None),
        ("default", "string", None),
        ("default", 1, None),
        ("default", "3.14", None),
        ("default", "", None),
        ("array", (180, 90), (180, 90)),
        ("array", [180, 90], (180, 90)),
        ("array", "[180, -90]", (180, -90)),
        #  ('array', {'lon': 180, 'lat': 90}, None),
        ("array", [181, 90], None),
        ("array", [0, 91], None),
        ("array", "180,90", None),
        ("array", "string", None),
        ("array", 1, None),
        ("array", "3.14", None),
        ("array", "", None),
        #  ('object', {'lon': 180, 'lat': 90}, (180, 90)),
        ("object", '{"lon": 180, "lat": 90}', (180, 90)),
        ("object", "[180, -90]", None),
        ("object", {"lon": 181, "lat": 90}, None),
        ("object", {"lon": 180, "lat": -91}, None),
        #  ('object', [180, -90], None),
        ("object", "180,90", None),
        ("object", "string", None),
        ("object", 1, None),
        ("object", "3.14", None),
        ("object", "", None),
    ],
)
def test_geopoint_read_cell(format, source, target):
    field = Field.from_descriptor({"name": "name", "type": "geopoint", "format": format})
    cell, notes = field.read_cell(source)
    assert cell == target


@pytest.mark.parametrize(
    "format, source",
    [
        ("array", "[1.1234567890123456789, -2.5e-18]"),
        ("object", '{"lon": 1.1234567890123456789, "lat": -2.5e-18}'),
    ],
)
def test_geopoint_round_trips_json_numbers_without_losing_precision(format, source):
    field = Field.from_descriptor({"name": "point", "type": "geopoint", "format": format})
    cell, notes = field.read_cell(source)
    assert notes is None
    assert cell == (Decimal("1.1234567890123456789"), Decimal("-2.5e-18"))

    output, notes = field.write_cell(cell)
    assert notes is None
    assert json.loads(output, parse_float=Decimal) == json.loads(
        source, parse_float=Decimal
    )


def test_geopoint_accepts_native_lon_lat_object():
    field = Field.from_descriptor(
        {"name": "point", "type": "geopoint", "format": "object"}
    )
    cell, notes = field.read_cell({"lat": 2.2, "lon": 1.1})
    assert notes is None
    assert cell == (Decimal("1.1"), Decimal("2.2"))
    output, notes = field.write_cell(cell)
    assert notes is None
    assert json.loads(output) == {"lon": 1.1, "lat": 2.2}


def test_geopoint_rejects_non_finite_json_coordinates():
    field = Field.from_descriptor(
        {"name": "point", "type": "geopoint", "format": "array"}
    )
    cell, notes = field.read_cell("[NaN, 2]")
    assert cell is None
    assert notes is not None
