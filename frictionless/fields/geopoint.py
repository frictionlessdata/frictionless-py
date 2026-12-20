from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation
from typing import Any, NamedTuple

import attrs

from ..schema import Field


@attrs.define(kw_only=True, repr=False)
class GeopointField(Field):
    type = "geopoint"
    builtin = True
    supported_constraints = [
        "required",
        "enum",
    ]

    # Read

    def create_value_reader(self):
        # Create reader
        def value_reader(cell: Any):
            try:
                if isinstance(cell, str):
                    if self.format == "default":
                        lon, lat = cell.split(",")
                        cell = (Decimal(lon), Decimal(lat))
                    else:
                        cell = json.loads(cell, parse_float=Decimal)
                        expected_type = dict if self.format == "object" else list
                        if not isinstance(cell, expected_type):
                            return None

                if self.format == "object" and isinstance(cell, dict):
                    if len(cell) != 2:
                        return None
                    cell = (cell["lon"], cell["lat"])

                lon, lat = cell
                if self.format in ("array", "object"):
                    lon, lat = Decimal(str(lon)), Decimal(str(lat))
                if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                    return None
            except (InvalidOperation, KeyError, TypeError, ValueError):
                return None
            return geopoint(lon, lat)

        return value_reader

    # Write

    def create_value_writer(self):
        # Create writer
        def value_writer(cell: Any):
            if self.format not in ("array", "object"):
                return ",".join(map(str, cell))

            try:
                lon, lat = (Decimal(str(coordinate)) for coordinate in cell)
            except (InvalidOperation, TypeError, ValueError):
                return None
            if not (lon.is_finite() and lat.is_finite()):
                return None

            # Decimal's finite representation is a JSON number, without a float conversion.
            if self.format == "array":
                return f"[{lon}, {lat}]"
            return f'{{"lon": {lon}, "lat": {lat}}}'

        return value_writer


# Internal


class geopoint(NamedTuple):
    lon: int | float | Decimal
    lat: int | float | Decimal

    def __repr__(self):
        return str([float(self[0]), float(self[1])])
