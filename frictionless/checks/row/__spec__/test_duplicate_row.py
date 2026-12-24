from frictionless import Checklist, Resource, checks

# General


def test_validate_duplicate_row():
    resource = Resource("data/duplicate-rows.csv")
    checklist = Checklist(checks=[checks.duplicate_row()])
    report = resource.validate(checklist)
    assert report.flatten(["rowNumber", "fieldNumber", "type"]) == [
        [4, None, "duplicate-row"],
    ]


def test_validate_duplicate_row_valid():
    resource = Resource("data/table.csv")
    checklist = Checklist.from_descriptor({"checks": [{"type": "duplicate-row"}]})
    report = resource.validate(checklist)
    assert report.flatten(["rowNumber", "fieldNumber", "type"]) == []


def test_validate_duplicate_row_cells_containing_the_joining_character():
    source = [["address", "city"], ["a,b", "c"], ["a", "b,c"], ["a,b", "c"]]
    checklist = Checklist(checks=[checks.duplicate_row()])
    report = Resource(source).validate(checklist)
    assert report.flatten(["rowNumber", "fieldNumber", "type", "note"]) == [
        [4, None, "duplicate-row", 'the same as row at position "2"'],
    ]


def test_validate_duplicate_row_missing_value_and_none_string_differ():
    source = [["name", "tag"], ["None", "x"], [None, "x"], ["None", "x"]]
    checklist = Checklist(checks=[checks.duplicate_row()])
    report = Resource(source).validate(checklist)
    assert report.flatten(["rowNumber", "fieldNumber", "type", "note"]) == [
        [4, None, "duplicate-row", 'the same as row at position "2"'],
    ]
