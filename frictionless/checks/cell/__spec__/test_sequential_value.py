from frictionless import Checklist, Resource, checks

# General


def test_validate_sequential_value():
    source = [
        ["row", "index2", "index3"],
        [2, 1, 1],
        [3, 2, 3],
        [4, 3, 5],
        [5, 5, 6],
        [6],
    ]
    resource = Resource(source)
    checklist = Checklist(
        checks=[
            checks.sequential_value(field_name="index2"),
            checks.sequential_value(field_name="index3"),
        ],
    )
    report = resource.validate(checklist)
    assert report.flatten(["rowNumber", "fieldNumber", "type"]) == [
        [3, 3, "sequential-value"],
        [5, 2, "sequential-value"],
        [6, 2, "missing-cell"],
        [6, 3, "missing-cell"],
    ]


def test_validate_sequential_value_skips_zero():
    resource = Resource([["id"], [-2], [-1], [1], [2]])
    checklist = Checklist(checks=[checks.sequential_value(field_name="id")])
    report = resource.validate(checklist)
    assert report.flatten(["rowNumber", "fieldNumber", "type"]) == [
        [4, 1, "sequential-value"],
    ]


def test_validate_sequential_value_crosses_zero():
    resource = Resource([["id"], [-2], [-1], [0], [1]])
    checklist = Checklist(checks=[checks.sequential_value(field_name="id")])
    report = resource.validate(checklist)
    assert report.valid


def test_validate_sequential_value_non_existent_field():
    source = [
        ["row", "name"],
        [2, "Alex"],
        [3, "Brad"],
    ]
    resource = Resource(source)
    checklist = Checklist.from_descriptor(
        {
            "checks": [
                {"type": "sequential-value", "fieldName": "row"},
                {"type": "sequential-value", "fieldName": "bad"},
            ]
        }
    )
    report = resource.validate(checklist)
    assert report.flatten(["rowNumber", "fieldNumber", "type"]) == [
        [None, None, "check-error"],
    ]
