# Yearmonth Field

## Overview

A specific month in a specific year as per XMLSchema gYearMonth. Usual lexical representation is: YYYY-MM. Read more in [Table Schema Standard](https://specs.frictionlessdata.io/table-schema/#yearmonth).

## Example

```python script tabs=Python
from frictionless import Schema, extract, fields

data = [['name'], ['2022-08']]
rows = extract(data, schema=Schema(fields=[fields.YearmonthField(name='name')]))
print(rows)
```

Set `format` using Python date directives to read and write a different year and month format.
For example, `fields.YearmonthField(name="month", format="%m.%Y")` reads and writes March 2026 as `03.2026`.

## Reference

```yaml reference
references:
  - frictionless.fields.YearmonthField
```
