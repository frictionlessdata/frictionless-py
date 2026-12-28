import pytest

from frictionless import Pipeline, steps
from frictionless.resources import TableResource

# General


def test_step_field_pack():
    source = TableResource(path="data/transform.csv")
    pipeline = Pipeline(
        steps=[
            steps.field_pack(name="details", from_names=["name", "population"]),
        ],
    )
    target = source.transform(pipeline)
    assert target.schema.to_descriptor() == {
        "fields": [
            {"name": "id", "type": "integer"},
            {"name": "details", "type": "array"},
        ]
    }
    assert target.read_rows()[0] == {
        "id": 1,
        "details": ["germany", "83"],
    }


def test_step_field_pack_header_preserve():
    source = TableResource(path="data/transform.csv")
    pipeline = Pipeline(
        steps=[
            steps.field_pack(
                name="details", from_names=["name", "population"], preserve=True
            )
        ],
    )
    target = source.transform(pipeline)
    assert target.schema.to_descriptor() == {
        "fields": [
            {"name": "id", "type": "integer"},
            {"name": "name", "type": "string"},
            {"name": "population", "type": "integer"},
            {"name": "details", "type": "array"},
        ]
    }
    assert target.read_rows()[0] == {
        "id": 1,
        "name": "germany",
        "population": 83,
        "details": ["germany", "83"],
    }


def test_step_field_pack_object():
    source = TableResource(path="data/transform.csv")
    pipeline = Pipeline(
        steps=[
            steps.field_pack(
                name="details",
                from_names=["name", "population"],
                as_object=True,
                preserve=True,
            )
        ],
    )
    target = source.transform(pipeline)
    assert target.schema.to_descriptor() == {
        "fields": [
            {"name": "id", "type": "integer"},
            {"name": "name", "type": "string"},
            {"name": "population", "type": "integer"},
            {"name": "details", "type": "object"},
        ]
    }
    assert target.read_rows()[0] == {
        "id": 1,
        "name": "germany",
        "population": 83,
        "details": {"name": "germany", "population": "83"},
    }


@pytest.mark.parametrize("as_object", [False, True])
@pytest.mark.parametrize("preserve", [False, True])
def test_step_field_pack_repeat_reads(as_object, preserve):
    source = TableResource(path="data/transform.csv")
    assert len(source.read_rows()) == 3
    target = source.transform(
        Pipeline(
            steps=[
                steps.field_pack(
                    name="details",
                    from_names=["name", "population"],
                    as_object=as_object,
                    preserve=preserve,
                )
            ]
        )
    )
    first = [dict(row) for row in target.read_rows()]
    assert len(first) == 3
    assert [dict(row) for row in target.read_rows()] == first
    assert [dict(row) for row in source.read_rows()] == first
