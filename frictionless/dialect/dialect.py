from __future__ import annotations

import warnings
from itertools import groupby
from typing import TYPE_CHECKING, Any, ClassVar, Iterable, List, Optional, Union

import attrs

from .. import errors, helpers, settings
from ..exception import FrictionlessException
from ..metadata import Metadata
from ..platform import platform
from .control import Control
from .factory import Factory

if TYPE_CHECKING:
    from .. import types


@attrs.define(kw_only=True, repr=False)
class Dialect(Metadata, metaclass=Factory):
    """Dialect representation"""

    descriptor: Optional[Union[types.IDescriptor, str]] = attrs.field(
        default=None, kw_only=False
    )
    """
    # TODO: add docs
    """

    _schema_profile: Optional[str] = attrs.field(default=None, alias="schema_profile")
    """
    `$schema` property value, a JSON-schema profile URL this metadata follows.
    See `Metadata._schema_profile`.
    """

    name: Optional[str] = None
    """
    A short url-usable (and preferably human-readable) name.
    This MUST be lower-case and contain only alphanumeric characters
    along with “_” or “-” characters.
    """

    type: ClassVar[Union[str, None]] = None
    """
    Type of the object
    """

    title: Optional[str] = None
    """
    A human-oriented title for the Dialect.
    """

    description: Optional[str] = None
    """
    A brief description of the Dialect.
    """

    header: bool = settings.DEFAULT_HEADER
    """
    If true, the header will be read else header will be skipped.
    """

    header_rows: List[int] = attrs.field(factory=settings.DEFAULT_HEADER_ROWS.copy)
    """
    Specifies the row numbers for the header. Default is [1]. With several rows,
    the cells of each column are merged into one label: identical values on
    consecutive rows are kept once and blank cells are ignored.
    """

    header_join: str = settings.DEFAULT_HEADER_JOIN
    """
    Separator to join the header rows of a column into one label. The default value
    is " " and other values could be ":", "-" etc.
    """

    header_case: bool = settings.DEFAULT_HEADER_CASE
    """
    If set to false, it does case insensitive matching of header. The default value
    is True.
    """

    comment_char: Optional[str] = None
    """
    Specifies char used to comment the rows. The default value is None.
    For example: "#".
    """

    comment_rows: List[int] = attrs.field(factory=list)
    """
    A list of rows to ignore, for example: [1, 2]. Row numbers refer to the
    source file: ignored rows are not read but still count in the numbering.
    """

    skip_blank_rows: bool = False
    """
    Ignores rows if they are completely blank
    """

    controls: List[Control] = attrs.field(factory=list)
    """
    A list of controls which defines different aspects of reading data.
    """

    def __bool__(self):
        return bool(self.controls) or bool(self.to_descriptor())

    # Describe

    @staticmethod
    def describe(source: Optional[Any] = None, **options: Any) -> Dialect:
        """Describe the given source as a dialect

        Parameters:
            source (any): data source
            **options (dict): describe resource options

        Returns:
            Dialect: file dialect
        """
        Resource = platform.frictionless.Resource
        metadata = Resource.describe(source, type="dialect", **options)
        assert isinstance(metadata, Dialect)
        return metadata

    # Controls

    def add_control(self, control: Control) -> None:
        """Add new control to the schema"""
        if self.has_control(control.type):
            error = errors.DialectError(note=f'control "{control.type}" already exists')
            raise FrictionlessException(error)
        self.controls.append(control)
        control.schema = self

    def has_control(self, type: str):
        """Check if control is present"""
        for control in self.controls:
            if control.type == type:
                return True
        return False

    def get_control(self, type: str) -> Control:
        """Get control by type"""
        for control in self.controls:
            if control.type == type:
                return control
        error = errors.DialectError(note=f'control "{type}" does not exist')
        raise FrictionlessException(error)

    def set_control(self, control: Control) -> Optional[Control]:
        """Set control by type"""
        if self.has_control(control.type):
            prev_control = self.get_control(control.type)
            index = self.controls.index(prev_control)
            self.controls[index] = control
            control.schema = self
            return prev_control
        self.add_control(control)

    # Read

    def read_labels(self, sample: types.ISample) -> List[str]:
        if not self.header:
            return []

        first_content_row_number = self._first_content_row_number()
        comment_filter = self.create_comment_filter()

        # Collect the rows holding the labels
        label_rows: List[List[str]] = []
        for row_number, cells in enumerate(sample, start=1):
            if comment_filter:
                if not comment_filter(row_number, cells):
                    continue
            if row_number in self.header_rows:
                label_rows.append(helpers.stringify_label(cells))
            if row_number >= first_content_row_number:
                break

        # Build one label per column, even if blank, to keep columns aligned
        labels: List[str] = []
        column_count = max((len(row) for row in label_rows), default=0)

        for index in range(column_count):
            column = [row[index] for row in label_rows if index < len(row)]

            # Vertically merged cells, once filled, repeat on consecutive rows
            unrepeated_cells = [cell for cell, _ in groupby(column)]
            non_blank_cells = [cell for cell in unrepeated_cells if cell]

            labels.append(self.header_join.join(non_blank_cells))

        return labels

    def read_fragment(self, sample: types.ISample):
        # Collect fragment
        fragment: List[List[Any]] = []
        for _, cells in self.read_enumerated_content_stream(sample):
            fragment.append(cells)

        return fragment

    def read_enumerated_content_stream(self, cell_stream: Iterable[List[Any]]):
        first_content_row_number = self._first_content_row_number()
        comment_filter = self.create_comment_filter()
        blank_filter = self.create_blank_filter()

        # Emit content stream
        for row_number, cells in enumerate(cell_stream, start=1):
            if row_number < first_content_row_number:
                continue
            if comment_filter:
                if not comment_filter(row_number, cells):
                    continue
            if blank_filter:
                if not blank_filter(cells):
                    continue
            yield (row_number, cells)

    # Filter

    def _first_content_row_number(self):
        if self.header and self.header_rows:
            return self.header_rows[-1] + 1
        return 1

    def create_comment_filter(self):
        if not self.comment_char and not self.comment_rows:
            return None

        # Create filter
        def comment_filter(row_number: int, cells: List[Any]):
            if self.comment_char:
                if cells and isinstance(cells[0], str):
                    if cells[0].startswith(self.comment_char):
                        return False
            if self.comment_rows:
                if row_number in self.comment_rows:
                    return False
            return True

        return comment_filter

    def create_blank_filter(self):
        if not self.skip_blank_rows:
            return None

        # Create filter
        def blank_filter(cells: List[Any]):
            for cell in cells:
                if cell not in [None, ""]:
                    return True
            return False

        return blank_filter

    # Metadata

    metadata_type = "dialect"
    metadata_v2_profile = "https://datapackage.org/profiles/2.0/tabledialect.json"
    """
    Canonical Data Package v2 profile URL (used by `upgrade`).
    """
    metadata_Error = errors.DialectError
    metadata_profile = {
        "type": "object",
        "properties": {
            "name": {"type": "string", "pattern": settings.NAME_PATTERN},
            "type": {"type": "string", "pattern": settings.TYPE_PATTERN},
            "title": {"type": "string"},
            "description": {"type": "string"},
            "header": {"type": "boolean"},
            "headerRows": {"type": "array"},
            "headerJoin": {"type": "string"},
            "headerCase": {"type": "boolean"},
            "commentChar": {"type": "string"},
            "commentRows": {"type": "array"},
            "skipBlankRows": {"type": "boolean"},
        },
    }

    @classmethod
    def metadata_select_property_class(cls, name: str):
        if name == "controls":
            return Control

    @classmethod
    def metadata_transform(cls, descriptor: types.IDescriptor):
        super().metadata_transform(descriptor)

        # Csv (standards@1)
        for name in CSV_PROPS_V1:
            value = descriptor.pop(name, None)
            if value is not None:
                descriptor.setdefault("csv", {})
                descriptor["csv"][name] = value

    @classmethod
    def metadata_import(cls, descriptor: types.IDescriptor, **options: Any):  # type: ignore
        dialect = super().metadata_import(descriptor, **options)

        # Encoding is a resource property, so it has no effect here
        if "encoding" in dialect.custom:
            note = 'Dialect "encoding" is ignored, because it is a resource property. '
            note += "Set it on the resource or use `--encoding` in the command line"
            warnings.warn(note, UserWarning)

        # Controls
        for type, item in dialect.custom.items():
            if isinstance(item, dict):
                item["type"] = type
                control = Control.from_descriptor(item)  # type: ignore
                dialect.add_control(control)

        return dialect

    def metadata_export(self):  # type: ignore
        from ..system import system

        descriptor = super().metadata_export()

        # Controls
        for control in self.controls:
            control_descriptor = control.to_descriptor()
            type = control_descriptor.pop("type")
            if control_descriptor:
                descriptor[type] = control_descriptor

        # Csv (standards/v1)
        if system.standards == "v1":
            for name, value in descriptor.pop("csv", {}).items():
                descriptor[name] = value

        return descriptor


# Internal

CSV_PROPS_V1 = [
    "delimiter",
    "lineTerminator",
    "quoteChar",
    "doubleQuote",
    "escapeChar",
    "nullSequence",
    "skipInitialSpace",
]
