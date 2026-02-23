from __future__ import annotations

from dataclasses import dataclass


class BitIOError(ValueError):
    """Raised for invalid bit I/O operations."""


@dataclass
class BitWriter:
    _current_byte: int = 0
    _bit_count: int = 0

    def __post_init__(self) -> None:
        self._buffer = bytearray()

    def write(self, value: int, bits: int) -> None:
        if bits < 0:
            raise BitIOError("bits must be non-negative")
        if bits == 0:
            return
        if value < 0 or value >= (1 << bits):
            raise BitIOError("value does not fit in requested bit width")

        for shift in range(bits - 1, -1, -1):
            bit = (value >> shift) & 1
            self._current_byte = (self._current_byte << 1) | bit
            self._bit_count += 1
            if self._bit_count == 8:
                self._buffer.append(self._current_byte)
                self._current_byte = 0
                self._bit_count = 0

    def to_bytes(self) -> bytes:
        if self._bit_count:
            self._current_byte <<= (8 - self._bit_count)
            self._buffer.append(self._current_byte)
            self._current_byte = 0
            self._bit_count = 0
        return bytes(self._buffer)


@dataclass
class BitReader:
    data: bytes

    def __post_init__(self) -> None:
        self._index = 0
        self._current_byte = 0
        self._bit_count = 0

    def read(self, bits: int) -> int:
        if bits < 0:
            raise BitIOError("bits must be non-negative")
        if bits == 0:
            return 0

        value = 0
        for _ in range(bits):
            if self._bit_count == 0:
                if self._index >= len(self.data):
                    raise EOFError("unexpected end of bitstream")
                self._current_byte = self.data[self._index]
                self._index += 1
                self._bit_count = 8

            self._bit_count -= 1
            bit = (self._current_byte >> self._bit_count) & 1
            value = (value << 1) | bit

        return value
