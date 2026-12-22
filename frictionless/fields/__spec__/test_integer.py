from decimal import Decimal, localcontext

import pytest

from frictionless import Field, Resource, Schema, fields

# General


@pytest.mark.parametrize(
    "format, source, target, options",
    [
        ("default", 1, 1, {}),
        ("default", 1 << 63, 1 << 63, {}),
        ("default", "1", 1, {}),
        ("default", 1.0, 1, {}),
        ("default", "000835", 835, {}),
        ("default", "0", 0, {}),
        ("default", "00", 0, {}),
        ("default", "01", 1, {}),
        ("default", " 01 ", 1, {}),
        ("default", "0.0003", None, {}),
        ("default", "00", 0, {"bareNumber": False}),
        ("default", "01", 1, {"bareNumber": False}),
        ("default", Decimal("1.0"), 1, {}),
        ("default", Decimal("1e40"), 10**40, {}),
        ("default", Decimal("Infinity"), None, {}),
        ("default", Decimal("-Infinity"), None, {}),
        ("default", Decimal("sNaN"), None, {}),
        ("default", Decimal("NaN"), None, {}),
        ("default", "1$", 1, {"bareNumber": False}),
        ("default", "ab1$", 1, {"bareNumber": False}),
        ("default", "-12 €", -12, {"bareNumber": False}),
        ("default", "-12€", -12, {"bareNumber": False}),
        ("default", "€-12", -12, {"bareNumber": False}),
        ("default", "€ -12", -12, {"bareNumber": False}),
        ("default", True, None, {}),
        ("default", False, None, {}),
        ("default", 3.14, None, {}),
        ("default", "3.14", None, {}),
        ("default", Decimal("3.14"), None, {}),
        ("default", "", None, {}),
    ],
)
def test_integer_read_cell(format, source, target, options):
    descriptor = {"name": "name", "type": "integer", "format": format}
    descriptor.update(options)
    field = Field.from_descriptor(descriptor)
    cell, notes = field.read_cell(source)
    assert cell == target


def test_integer_decimal_ignores_context_precision():
    field = Field.from_descriptor({"name": "amount", "type": "integer"})
    with localcontext() as context:
        context.prec = 2
        assert field.read_cell(Decimal("-12345.00")) == (-12345, None)
        cell, notes = field.read_cell(Decimal("12345.001"))
        assert cell is None
        assert notes and "type" in notes


def test_integer_decimal_resource_validation_issue_1838():
    resource = Resource(
        data=[["amount"], [Decimal("1e40")], [Decimal("Infinity")], [Decimal("2.5")]],
        schema=Schema(fields=[fields.IntegerField(name="amount")]),
    )
    report = resource.validate()
    assert report.flatten(["rowNumber", "fieldName", "type"]) == [
        [3, "amount", "type-error"],
        [4, "amount", "type-error"],
    ]
