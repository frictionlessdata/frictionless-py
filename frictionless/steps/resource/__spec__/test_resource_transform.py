import json

from frictionless import Package, Pipeline, steps
from frictionless.resources import TableResource

# General


def test_step_resource_transform():
    source = Package("data/package/datapackage.json")
    pipeline = Pipeline(
        steps=[
            steps.resource_update(name="data", descriptor={"title": "It's our data"}),
            steps.resource_remove(name="data2"),
            steps.resource_add(name="data2", descriptor={"path": "data2.csv"}),
            steps.resource_transform(
                name="data",
                steps=[
                    steps.cell_set(field_name="description", value="Zeroed"),
                    steps.cell_set(field_name="amount", value=0),
                ],
            ),
            steps.resource_transform(
                name="data2",
                steps=[
                    steps.cell_set(field_name="comment", value="It works!"),
                ],
            ),
        ],
    )
    target = source.transform(pipeline)
    assert target.resource_names == ["data", "data2"]
    assert target.get_table_resource("data").read_rows() == [
        {"id": "A3001", "name": "Taxes", "description": "Zeroed", "amount": 0},
        {"id": "A5032", "name": "Parking Fees", "description": "Zeroed", "amount": 0},
    ]
    assert target.get_table_resource("data2").read_rows() == [
        {"parent": "A3001", "comment": "It works!"},
        {"parent": "A3001", "comment": "It works!"},
        {"parent": "A5032", "comment": "It works!"},
    ]


def test_resource_transform_nested_steps_round_trip():
    pipeline = Pipeline(
        steps=[
            steps.resource_transform(
                name="items",
                steps=[steps.field_add(name="note"), steps.table_normalize()],
            )
        ]
    )
    descriptor = json.loads(pipeline.to_json())
    assert descriptor == pipeline.to_descriptor()
    assert descriptor["steps"][0]["steps"] == [
        {"type": "field-add", "name": "note"},
        {"type": "table-normalize"},
    ]
    assert Pipeline.from_descriptor(descriptor).to_descriptor() == descriptor


def test_resource_transform_runs_nested_steps_from_descriptor():
    step = {"type": "cell-set", "fieldName": "note", "value": "done"}
    pipeline = Pipeline.from_descriptor(
        {"steps": [{"type": "resource-transform", "name": "items", "steps": [step]}]}
    )
    source = Package(resources=[TableResource(name="items", data=[["note"], ["draft"]])])
    target = source.transform(pipeline)
    assert target.get_table_resource("items").read_rows() == [{"note": "done"}]
