import sqlalchemy as sa

from frictionless import Schema, formats

# Read


def test_sql_mapper_read_schema():
    mapper = formats.sql.SqlMapper("postgresql")
    schema = Schema.describe("data/table.csv")
    table = mapper.write_schema(schema, table_name="table")
    schema = mapper.read_schema(table)
    assert schema.get_field("id").type == "integer"
    assert schema.get_field("name").type == "string"


def test_sql_mapper_read_field():
    mapper = formats.sql.SqlMapper("postgresql")
    field1 = mapper.read_field(sa.Column("id", sa.Integer()))
    field2 = mapper.read_field(sa.Column("name", sa.Text()))
    assert field1.type == "integer"
    assert field2.type == "string"


# Write


def test_sql_mapper_write_schema():
    mapper = formats.sql.SqlMapper("postgresql")
    schema = Schema.describe("data/table.csv")
    table = mapper.write_schema(schema, table_name="table")
    assert table.name == "table"
    assert len(table.columns) == 2
    assert len(table.constraints) == 1


def test_sql_mapper_write_field():
    mapper = formats.sql.SqlMapper("postgresql")
    schema = Schema.describe("data/table.csv")
    field1, field2 = schema.fields
    column1 = mapper.write_field(field1, table_name="table")
    column2 = mapper.write_field(field2, table_name="table")
    assert isinstance(column1.type, sa.Integer)
    assert isinstance(column2.type, sa.Text)


def test_sql_mapper_large_integer_column():
    from sqlalchemy.schema import CreateTable

    mapper = formats.sql.SqlMapper("postgresql")
    schema = Schema.from_descriptor(
        {"fields": [{"name": "account_code", "type": "integer"}]}
    )
    table = mapper.write_schema(schema, table_name="accounts")
    assert "account_code BIGINT" in str(CreateTable(table).compile(dialect=mapper.dialect))
    assert mapper.read_schema(table).get_field("account_code").type == "integer"


def test_sql_mapper_integer_other_dialects_unchanged():
    for dialect in ("sqlite", "mysql"):
        assert formats.sql.SqlMapper(dialect).write_type("integer") is sa.Integer
