from hashlib import sha256

import pytest

from frictionless import Package, Pipeline, Resource, Schema, steps, transform
from frictionless.resources import TableResource

# General


def test_step_resource_update():
    source = Package("data/package/datapackage.json")
    pipeline = Pipeline(
        steps=[
            steps.resource_update(name="data", descriptor={"title": "New title"}),
        ],
    )
    target = source.transform(pipeline)
    assert target.get_resource("data").title == "New title"


def test_step_resource_update_new_name():
    source = Package("data/package/datapackage.json")
    pipeline = Pipeline(
        steps=[
            steps.resource_update(name="data", descriptor={"name": "new-name"}),
        ],
    )
    target = source.transform(pipeline)
    assert target.get_resource("new-name").path == "data.csv"


# Bugs


@pytest.mark.parametrize("formula", ["name != france", "name != 'france'"])
def test_step_resource_update_written_path_issue_1572(tmp_path, monkeypatch, formula):
    monkeypatch.chdir(tmp_path)
    # The unquoted expression in the reproducer treats france as a column.
    (tmp_path / "in.csv").write_text(
        "id,name,france\n1,germany,france\n2,france,france\n3,spain,france\n"
    )
    pipeline = Pipeline(
        steps=[
            steps.field_update(
                name="id", descriptor={"name": "pkey", "title": "Primary Key"}
            ),
            steps.row_filter(formula=formula),
            steps.table_write(path="out.csv"),
            steps.resource_update(name="data", descriptor={"path": "out.csv"}),
        ],
    )
    resource = Resource(path="in.csv")
    assert isinstance(resource, TableResource)
    resource.transform(pipeline)

    view = resource.to_view()
    assert "pkey" in view and "germany" in view
    assert resource.path == "out.csv"
    assert resource.data is None
    assert resource.scheme == "file"
    assert resource.format == "csv"
    assert resource.mediatype == "text/csv"
    assert resource.schema.get_field("pkey").title == "Primary Key"
    assert resource.validate().valid
    assert resource.read_rows() == [
        {"pkey": 1, "name": "germany", "france": "france"},
        {"pkey": 3, "name": "spain", "france": "france"},
    ]

    resource.infer(stats=True)
    content = (tmp_path / "out.csv").read_bytes()
    assert resource.hash == f"sha256:{sha256(content).hexdigest()}"
    assert resource.bytes == len(content)
    assert resource.fields == 3
    assert resource.rows == 2


def test_step_resource_update_path_to_data():
    resource = TableResource(path="data/table.csv")
    resource.infer(stats=True)
    data = [["id", "name"], [3, "spain"]]
    resource.transform(Pipeline(steps=[steps.resource_update(descriptor={"data": data})]))

    assert resource.path is None
    assert resource.to_descriptor()["data"] == data
    assert resource.format == "inline"
    assert not resource.scheme
    assert resource.mediatype is None
    assert resource.hash is None
    assert resource.bytes is None
    assert resource.fields is None
    assert resource.rows is None
    assert resource.stats.sha256 is None
    assert resource.stats.rows is None
    assert resource.validate().valid
    assert resource.read_rows() == [{"id": 3, "name": "spain"}]


def test_step_resource_update_path_with_explicit_metadata(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "table.dat").write_text("id,name\n1,germany\n2,france\n")
    resource = TableResource(data=[["id", "name"], [3, "spain"]])
    resource.infer(stats=True)
    descriptor = {
        "path": "table.dat",
        "format": "csv",
        "mediatype": "text/plain",
        "rows": 2,
        "stats": {"fields": 2},
    }
    resource.transform(Pipeline(steps=[steps.resource_update(descriptor=descriptor)]))

    assert resource.data is None
    assert resource.format == "csv"
    assert resource.mediatype == "text/plain"
    assert resource.hash is None
    assert resource.rows == 2
    assert resource.fields == 2
    assert resource.stats.rows is None
    assert resource.validate().valid


def test_step_resource_update_package_source():
    resource = TableResource(name="data", path="data/table.csv")
    resource.infer(stats=True)
    package = Package(resources=[resource])
    data = [["id", "name"], [3, "spain"]]
    package.transform(
        Pipeline(steps=[steps.resource_update(name="data", descriptor={"data": data})])
    )
    inline = package.get_table_resource("data")
    assert inline.path is None
    assert inline.format == "inline"
    assert inline.validate().valid
    assert inline.read_rows() == [{"id": 3, "name": "spain"}]

    descriptor = {"path": "data/table.csv"}
    package.transform(
        Pipeline(steps=[steps.resource_update(name="data", descriptor=descriptor)])
    )
    table = package.get_table_resource("data")
    assert table.data is None
    assert table.format == "csv"
    assert table.validate().valid
    assert len(table.read_rows()) == 2


def test_step_resource_update_standalone_issue_1351():
    source = TableResource.from_descriptor("data/resource.json")
    pipeline = Pipeline(
        steps=[
            steps.resource_update(descriptor={"title": "New title"}),
        ],
    )
    target = source.transform(pipeline)
    assert target.title == "New title"


def test_step_resource_update_referenced_as_foreign_key():
    resource1 = TableResource(name="resource1", path="data/transform.csv")
    resource2 = TableResource(name="resource2")
    resource1.schema = Schema.from_descriptor(
        {
            "fields": [
                {"name": "id", "type": "integer"},
                {"name": "name", "type": "string"},
                {"name": "population", "type": "integer"},
            ],
            "primaryKey": ["id"],
        }
    )
    resource2.schema = Schema.from_descriptor(
        {
            "fields": [
                {"name": "id", "type": "integer"},
                {"name": "address", "type": "string"},
                {"name": "country_name", "type": "integer"},
            ],
            "primaryKey": ["id"],
            "foreignKeys": [
                {
                    "fields": ["country_name"],
                    "reference": {"fields": ["id"], "resource": "resource1"},
                }
            ],
        }
    )
    package = Package(name="test-package", resources=[resource1, resource2])
    transform(
        package,
        steps=[
            steps.resource_transform(
                name="resource1",
                steps=[
                    steps.resource_update(
                        name="resource1", descriptor={"name": "first-resource"}
                    )
                ],
            )
        ],
    )
    assert (
        package.get_resource("first-resource").validate().flatten(["title", "message"])
        == []
    )
    assert (
        package.get_resource("resource2").schema.foreign_keys[0]["reference"]["resource"]
        == "first-resource"
    )
