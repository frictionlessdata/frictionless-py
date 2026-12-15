from __future__ import annotations

from typing import List

import attrs

from .table import TableError


@attrs.define(kw_only=True, repr=False)
class HeaderError(TableError):
    """Header error representation.

    A base class for all the errors related to the resource header.
    """

    type = "header-error"
    title = "Header Error"
    description = "Cell Error"
    template = "Cell Error"
    tags = ["#table", "#header"]

    labels: List[str]
    """
    List of labels that has errors.
    """

    row_numbers: List[int]
    """
    One-based row numbers of all rows that form the header.
    A header can span several rows, so even a single row is reported as a list.
    """

    # Metadata

    metadata_profile_patch = {
        "properties": {
            "labels": {"type": "array", "items": {"type": "string"}},
            "rowNumbers": {"type": "array", "items": {"type": "integer"}},
        },
    }


class BlankHeaderError(HeaderError):
    type = "blank-header"
    title = "Blank Header"
    description = "This header is empty. A header should contain at least one value."
    template = "Header is completely blank"


class UnmatchedHeaderError(HeaderError):
    type = "unmatched-header"
    title = "Unmatched Header"
    description = 'With "fieldsMatch" set to "partial", the header must contain at least one of the fields defined in the schema.'
    template = "None of the fields defined in the schema is present in the header"
