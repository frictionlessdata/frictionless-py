import pytest

from frictionless import Check, FrictionlessException, errors, validate

# General


def test_check_from_descriptor_type_framework_v4():
    with pytest.warns(UserWarning):
        check = Check.from_descriptor({"code": "table-dimensions"})
        assert check.to_descriptor() == {"type": "table-dimensions"}


def test_check_from_descriptor_custom_class():
    class CustomCheck(Check):
        type = "custom-check"

        def validate_start(self):
            yield errors.Error(note="custom check error")

    descriptor = {"type": "custom-check"}
    check = CustomCheck.from_descriptor(descriptor)
    assert isinstance(check, CustomCheck)
    assert check.to_descriptor() == descriptor
    report = validate(source=[["a"], [1]], checks=[check])
    assert report.flatten(["note"]) == [["custom check error"]]

    with pytest.raises(FrictionlessException, match="is not supported"):
        Check.from_descriptor(descriptor)
