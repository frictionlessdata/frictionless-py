from __future__ import annotations

import io
import os
from tempfile import SpooledTemporaryFile

from ... import errors, types
from ...exception import FrictionlessException
from ...system import Loader


class StreamLoader(Loader):
    """Stream loader implementation."""

    # Read

    def read_byte_stream_create(self):  # type: ignore
        byte_stream = self.resource.data
        if isinstance(byte_stream, io.BytesIO) or (
            isinstance(byte_stream, SpooledTemporaryFile) and "b" in byte_stream.mode
        ):
            return BorrowedByteStream(byte_stream)
        name = getattr(byte_stream, "name", None)
        if name is None or not os.path.isfile(name):
            note = f"only local streams are supported: {byte_stream}"
            raise FrictionlessException(errors.SchemeError(note=note))
        if hasattr(byte_stream, "encoding"):
            try:
                byte_stream = open(byte_stream.name, "rb")  # type: ignore
            except Exception:
                note = f"cannot open a stream in the byte mode: {byte_stream}"
                raise FrictionlessException(errors.SchemeError(note=note))
        byte_stream = ReusableByteStream(byte_stream)  # type: ignore
        return byte_stream

    # Write

    def write_byte_stream_save(self, byte_stream: types.IByteStream):
        self.resource.data = byte_stream


# Internal


class BorrowedByteStream:
    """Restore a caller-owned stream instead of closing and reopening it."""

    def __init__(self, stream: types.IByteStream):
        self.__stream = stream
        self.__position = stream.tell()

    def __getattr__(self, name: str):
        return getattr(self.__stream, name)

    def close(self):
        if not self.__stream.closed:
            self.__stream.seek(self.__position)


class ReusableByteStream:
    def __init__(self, byte_stream: types.IByteStream):
        self.__byte_stream = byte_stream

    def __getattr__(self, name: str):
        return getattr(self.__byte_stream, name)

    def read(self, size: int = -1):
        if self.__byte_stream.closed:
            try:
                self.__byte_stream = open(self.__byte_stream.name, "rb")
            except Exception:
                note = "cannot re-open a byte stream: {self.__byte_stream}"
                raise FrictionlessException(errors.SchemeError(note=note))
        return self.__byte_stream.read(size)
