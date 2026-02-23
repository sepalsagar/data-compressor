from __future__ import annotations

import heapq
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

from .bitio import BitReader, BitWriter


class HuffmanError(ValueError):
    """Raised for invalid Huffman states or data."""


@dataclass(frozen=True)
class HuffmanTable:
    code_lengths: List[int]

    def __post_init__(self) -> None:
        if any(length < 0 for length in self.code_lengths):
            raise HuffmanError("code lengths must be non-negative")

    @property
    def alphabet_size(self) -> int:
        return len(self.code_lengths)


def build_code_lengths(frequencies: Sequence[int]) -> List[int]:
    if not frequencies:
        return []

    heap: List[Tuple[int, int, int | None, int | None]] = []
    next_node_id = len(frequencies)

    for symbol, freq in enumerate(frequencies):
        if freq > 0:
            heapq.heappush(heap, (freq, symbol, None, None))

    if not heap:
        return [0] * len(frequencies)

    if len(heap) == 1:
        only_symbol = heap[0][1]
        lengths = [0] * len(frequencies)
        lengths[only_symbol] = 1
        return lengths

    nodes: Dict[int, Tuple[int | None, int | None]] = {}

    while len(heap) > 1:
        freq_a, sym_a, left_a, right_a = heapq.heappop(heap)
        freq_b, sym_b, left_b, right_b = heapq.heappop(heap)

        node_a_id = sym_a if left_a is None else sym_a
        node_b_id = sym_b if left_b is None else sym_b

        if left_a is not None:
            nodes[sym_a] = (left_a, right_a)
        if left_b is not None:
            nodes[sym_b] = (left_b, right_b)

        merged_id = next_node_id
        next_node_id += 1
        nodes[merged_id] = (node_a_id, node_b_id)
        heapq.heappush(heap, (freq_a + freq_b, merged_id, node_a_id, node_b_id))

    _, root_id, left, right = heap[0]
    if left is not None:
        nodes[root_id] = (left, right)

    lengths = [0] * len(frequencies)

    def walk(node_id: int, depth: int) -> None:
        if node_id < len(frequencies):
            lengths[node_id] = max(depth, 1)
            return
        l_child, r_child = nodes[node_id]
        if l_child is None or r_child is None:
            raise HuffmanError("malformed huffman tree")
        walk(l_child, depth + 1)
        walk(r_child, depth + 1)

    walk(root_id, 0)
    return lengths


def build_canonical_codes(code_lengths: Sequence[int]) -> Dict[int, Tuple[int, int]]:
    pairs = sorted((length, symbol) for symbol, length in enumerate(code_lengths) if length > 0)
    if not pairs:
        return {}

    codes: Dict[int, Tuple[int, int]] = {}
    code = 0
    prev_length = pairs[0][0]

    for length, symbol in pairs:
        if length > prev_length:
            code <<= (length - prev_length)
            prev_length = length
        codes[symbol] = (code, length)
        code += 1

    return codes


def encode_symbols(symbols: Sequence[int], code_lengths: Sequence[int]) -> bytes:
    codes = build_canonical_codes(code_lengths)
    writer = BitWriter()
    for symbol in symbols:
        if symbol not in codes:
            raise HuffmanError(f"symbol {symbol} not present in code table")
        code, length = codes[symbol]
        writer.write(code, length)
    return writer.to_bytes()


def decode_symbols(payload: bytes, code_lengths: Sequence[int], count: int) -> List[int]:
    if count < 0:
        raise HuffmanError("count must be non-negative")
    if count == 0:
        return []

    codes = build_canonical_codes(code_lengths)
    if not codes:
        raise HuffmanError("cannot decode non-empty stream with empty code table")

    decode_map: Dict[Tuple[int, int], int] = {}
    max_length = 0
    for symbol, (code, length) in codes.items():
        decode_map[(code, length)] = symbol
        max_length = max(max_length, length)

    reader = BitReader(payload)
    out: List[int] = []
    for _ in range(count):
        code = 0
        matched = False
        for length in range(1, max_length + 1):
            code = (code << 1) | reader.read(1)
            symbol = decode_map.get((code, length))
            if symbol is not None:
                out.append(symbol)
                matched = True
                break
        if not matched:
            raise HuffmanError("invalid huffman code in stream")

    return out
