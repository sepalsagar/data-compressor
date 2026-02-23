from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import BinaryIO

MAGIC = b"DCMP"
VERSION = 1
FLAGS = 0
HEADER_STRUCT = struct.Struct("<4sBBIHHQII")
U16 = struct.Struct("<H")
U32 = struct.Struct("<I")


class FormatError(ValueError):
    """Raised for container format parsing/serialization errors."""


@dataclass(frozen=True)
class Header:
    block_size: int
    window_size: int
    lookahead_size: int
    original_size: int
    crc32: int
    num_blocks: int
    flags: int = FLAGS
    version: int = VERSION


def write_header(stream: BinaryIO, header: Header) -> None:
    stream.write(
        HEADER_STRUCT.pack(
            MAGIC,
            header.version,
            header.flags,
            header.block_size,
            header.window_size,
            header.lookahead_size,
            header.original_size,
            header.crc32,
            header.num_blocks,
        )
    )


def read_header(stream: BinaryIO) -> Header:
    raw = stream.read(HEADER_STRUCT.size)
    if len(raw) != HEADER_STRUCT.size:
        raise FormatError("file too short: missing header")

    magic, version, flags, block_size, window_size, lookahead_size, original_size, crc32, num_blocks = HEADER_STRUCT.unpack(raw)

    if magic != MAGIC:
        raise FormatError("invalid magic bytes")
    if version != VERSION:
        raise FormatError(f"unsupported version: {version}")
    if block_size == 0:
        raise FormatError("invalid block size in header")

    return Header(
        block_size=block_size,
        window_size=window_size,
        lookahead_size=lookahead_size,
        original_size=original_size,
        crc32=crc32,
        num_blocks=num_blocks,
        flags=flags,
        version=version,
    )


def write_u16(stream: BinaryIO, value: int) -> None:
    stream.write(U16.pack(value))


def read_u16(stream: BinaryIO) -> int:
    raw = stream.read(U16.size)
    if len(raw) != U16.size:
        raise FormatError("unexpected EOF while reading u16")
    return U16.unpack(raw)[0]


def write_u32(stream: BinaryIO, value: int) -> None:
    stream.write(U32.pack(value))


def read_u32(stream: BinaryIO) -> int:
    raw = stream.read(U32.size)
    if len(raw) != U32.size:
        raise FormatError("unexpected EOF while reading u32")
    return U32.unpack(raw)[0]
