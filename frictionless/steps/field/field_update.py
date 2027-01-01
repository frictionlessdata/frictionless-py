from __future__ import annotations

from copy import deepcopy
from typing import TYPE_CHECKING, Any, Optional

import attrs
import simpleeval  # type: ignore

from ...pipeline import Step
from ...platform import platform
from ...transformer.transformer import DataWithErrorHandling

if TYPE_CHECKING:
    from ... import types
    from ...resource import Resource


@attrs.define(kw_only=True, repr=False)
class field_update(Step):
    """Update field.

    This step can be added using the `steps` parameter
    for the `transform` function.

    """

    type = "field-update"

    name: str
    """
    Name of the field to update.
    """

    value: Optional[Any] = None
    """
    Cell value to set for the field.
    """

    formula: Optional[Any] = None
    """
    Evaluatable expressions to set the value for the field. The expressions
    are processed using simpleeval library.
    """

    function: Optional[Any] = None
    """
    Python function to set the value for the field.
    """

    descriptor: Optional[types.IDescriptor] = None
    """
    A descriptor for the field to set the metadata.
    """

    pass_row: bool = False
    """
    Pass the entire row as a second parameter for the transformation function if set to True.
    The first parameter (the value) remains unchanged.
    """

    # Transform

    def transform_resource(self, resource: Resource):
        function = self.function
        pass_row = self.pass_row
        table = resource.to_petl()  # type: ignore
        descriptor = deepcopy(self.descriptor) or {}
        new_name = descriptor.get("name")
        resource.schema.update_field(self.name, descriptor)
        if self.formula:
            function = lambda _, row: simpleeval.simple_eval(self.formula, names=row)  # type: ignore
            pass_row = True
        if function:
            resource.data = table.convert(self.name, function, pass_row=pass_row)  # type: ignore
        elif self.value:
            resource.data = table.update(self.name, self.value)  # type: ignore
        elif new_name and len(descriptor) == 1:
            # Keep consecutive header-only updates on one lazy row stream.
            data = resource.data
            previous = data.data if isinstance(data, DataWithErrorHandling) else data
            rename = {self.name: new_name}
            if isinstance(previous, _RenamedRows):
                resource.data = _RenamedRows(previous.source, previous.renames + [rename])
            else:
                resource.data = _RenamedRows(table, [rename])
        elif new_name:
            resource.data = table.rename({self.name: new_name})  # type: ignore
        if new_name and resource.schema.primary_key:
            resource.schema.primary_key.remove(self.name)
            resource.schema.primary_key.append(new_name)
            resources = resource.package.resources if resource.package else []
            # update name in all the resources where it is referenced
            for package_resource in resources:
                for index, fk in enumerate(package_resource.schema.foreign_keys):
                    fields = fk["reference"]["fields"]
                    if isinstance(fields, list):
                        if self.name in fk["reference"]["fields"]:
                            package_resource.schema.foreign_keys[index]["reference"][
                                "fields"
                            ].remove(self.name)
                            package_resource.schema.foreign_keys[index]["reference"][
                                "fields"
                            ].append(new_name)
                    else:
                        package_resource.schema.foreign_keys[index]["reference"][
                            "fields"
                        ] = new_name

                package_resource.schema.foreign_keys = (
                    package_resource.schema.foreign_keys
                )
            if resource.package:
                resource.package.metadata_descriptor_initial = (
                    resource.package.to_descriptor()
                )

    # Metadata

    metadata_profile_patch = {
        "required": ["name"],
        "properties": {
            "name": {"type": "string"},
            "value": {},
            "formula": {"type": "string"},
            "descriptor": {"type": "object"},
            "pass_row": {"type": "boolean"},
        },
    }


@attrs.define
class _RenamedRows:
    source: Any
    renames: list[dict[str, str]]

    def __iter__(self):
        rows = iter(self.source)
        header = next(rows, ())
        # Apply PETL's strict renames in order, including names from earlier steps.
        for rename in self.renames:
            header = next(iter(platform.petl.rename([header], rename)))
        yield header
        yield from rows
