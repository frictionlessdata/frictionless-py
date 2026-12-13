from __future__ import annotations

import attrs

from ...dialect import Control


@attrs.define(kw_only=True, repr=False)
class PandasControl(Control):
    """Pandas dialect representation"""

    type = "pandas"

    index: bool = True
    """Use primary key fields as the DataFrame index when writing."""

    metadata_profile_patch = {"properties": {"index": {"type": "boolean"}}}
