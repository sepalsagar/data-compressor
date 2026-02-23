from __future__ import annotations

from dataclasses import dataclass
from typing import List


class LZ77Error(ValueError):
    """Raised when token stream is invalid."""


@dataclass(frozen=True)
class Token:
    kind: str
    literal: int | None = None
    length: int | None = None
    distance: int | None = None


@dataclass(frozen=True)
class LZ77Config:
    window_size: int = 2048
    lookahead_size: int = 32
    min_match: int = 3
    max_chain: int = 64

    def __post_init__(self) -> None:
        if self.window_size < 1:
            raise LZ77Error("window_size must be >= 1")
        if self.lookahead_size < 3:
            raise LZ77Error("lookahead_size must be >= 3")
        if self.min_match < 2:
            raise LZ77Error("min_match must be >= 2")
        if self.min_match > self.lookahead_size:
            raise LZ77Error("min_match cannot exceed lookahead_size")
        if self.max_chain < 1:
            raise LZ77Error("max_chain must be >= 1")


def _hash_key(data: bytes, pos: int, key_len: int) -> int:
    value = 0
    for i in range(key_len):
        value = (value << 8) | data[pos + i]
    return value


def tokenize(data: bytes, config: LZ77Config) -> List[Token]:
    tokens: List[Token] = []
    n = len(data)
    if n == 0:
        return tokens

    key_len = min(config.min_match, 3)
    prev = [-1] * n
    head: dict[int, int] = {}

    def register_position(pos: int) -> None:
        if pos + key_len > n:
            return
        key = _hash_key(data, pos, key_len)
        prev[pos] = head.get(key, -1)
        head[key] = pos

    i = 0

    while i < n:
        best_length = 0
        best_distance = 0
        start = max(0, i - config.window_size)
        max_length = min(config.lookahead_size, n - i)

        if i + key_len <= n and max_length >= config.min_match:
            key = _hash_key(data, i, key_len)
            candidate = head.get(key, -1)
            chain_steps = 0
            while candidate >= start and candidate >= 0 and chain_steps < config.max_chain:
                length = 0
                while length < max_length and data[candidate + length] == data[i + length]:
                    length += 1
                if length >= config.min_match:
                    distance = i - candidate
                    if length > best_length or (length == best_length and distance < best_distance):
                        best_length = length
                        best_distance = distance
                        if best_length == max_length:
                            break
                candidate = prev[candidate]
                chain_steps += 1

        if best_length >= config.min_match:
            tokens.append(Token(kind="match", length=best_length, distance=best_distance))
            end = min(i + best_length, n)
            for pos in range(i, end):
                register_position(pos)
            i += best_length
        else:
            tokens.append(Token(kind="literal", literal=data[i]))
            register_position(i)
            i += 1

    return tokens


def detokenize(tokens: List[Token]) -> bytes:
    out = bytearray()
    for token in tokens:
        if token.kind == "literal":
            if token.literal is None:
                raise LZ77Error("literal token missing value")
            out.append(token.literal)
            continue

        if token.kind != "match":
            raise LZ77Error(f"unknown token kind: {token.kind}")
        if token.length is None or token.distance is None:
            raise LZ77Error("match token missing length/distance")
        if token.distance <= 0 or token.distance > len(out):
            raise LZ77Error("invalid match distance")
        if token.length <= 0:
            raise LZ77Error("invalid match length")

        for _ in range(token.length):
            out.append(out[-token.distance])

    return bytes(out)
