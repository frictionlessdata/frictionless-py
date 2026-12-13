---
script:
  basepath: data
---

# Pandas Format

Frictionless supports reading and writing Pandas dataframes.

```bash tabs=CLI
pip install frictionless[pandas]
pip install 'frictionless[pandas]' # for zsh shell
```

## Reading Data

You can read a Pandas dataframe:

```python tabs=Python
from frictionless import Resource

resource = Resource(df)
pprint(resource.read_rows())
```

## Writing Data

You can write a dataset to Pandas:

```python tabs=Python
from frictionless import Resource

resource = Resource('table.csv')
df = resource.to_pandas()
```

By default, a schema's primary key becomes the DataFrame index. A composite
primary key creates a MultiIndex. To keep the key fields as ordinary columns
in their original positions, pass `index=False`:

```python tabs=Python
from frictionless import Resource

resource = Resource('table.csv')
resource.infer()
resource.schema.primary_key = ['id']
df = resource.to_pandas(index=False)
pprint(list(df.columns))
```

This option leaves the resource schema unchanged. Without a primary key, both
modes use a RangeIndex.
