---
script:
  basepath: data
---

# Csv Format

CSV is a file format which you can you in Frictionless for reading and writing. Arguable it's the main Open Data format so it's supported very well in Frictionless.

## Reading Data

You can read this format using `Package/Resource`, for example:

```python script tabs=Python
from pprint import pprint
from frictionless import Resource

resource = Resource('table.csv')
pprint(resource.read_rows())
```

## Writing Data

The same is actual for writing:

```python script tabs=Python
from frictionless import Resource

source = Resource(data=[['id', 'name'], [1, 'english'], [2, 'german']])
target = source.write('table-output.csv')
print(target)
print(target.to_view())
```

## Configuration

There is a control to configure how Frictionless read and write files in this format. For example:

```python script tabs=Python
from frictionless import Resource, formats

resource = Resource(data=[['id', 'name'], [1, 'english'], [2, 'german']])
resource.write('tmp/table.csv', control=formats.CsvControl(delimiter=';'))
```

## Trim Whitespace Before Validation

`CsvControl(skip_initial_space=True)` skips spaces immediately after a delimiter. To remove leading and trailing whitespace from cell values, including quoted values, normalize the CSV before validating it:

```python
import csv

from frictionless import validate

with (
    open("input.csv", encoding="utf-8-sig", newline="") as source,
    open("cleaned.csv", "w", encoding="utf-8", newline="") as target,
):
    reader = csv.reader(source)
    writer = csv.writer(target)
    header = next(reader, None)
    if header is not None:
        writer.writerow(header)
        writer.writerows([cell.strip() for cell in row] for row in reader)

report = validate("cleaned.csv")
print(report.valid)
```

This keeps the header names and writes a separate file. The CSV reader and writer preserve quoted commas and embedded newlines. Use matching `delimiter` arguments on the reader and writer for a semicolon-separated file, and configure the same delimiter when validating it.

Stripping changes cell values and can turn whitespace-only cells into empty cells. Apply it when surrounding whitespace is insignificant for your data. Pass your schema to `validate` when checking against a predefined schema. For a package with several CSV resources, normalize each relevant file and update its resource path before validating the package.

## Reference

```yaml reference
references:
  - frictionless.formats.CsvControl
```

