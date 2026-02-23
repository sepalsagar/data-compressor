from __future__ import annotations

import binascii
import os
import tempfile
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, List

from .file_format import FormatError, Header, read_header, read_u16, read_u32, write_header, write_u16, write_u32
from .huffman import HuffmanError, build_code_lengths, decode_symbols, encode_symbols
from .lz77 import LZ77Config, LZ77Error, Token, detokenize, tokenize


class CodecError(ValueError):
    """Raised for compression/decompression failures."""


BLOCK_MODE_COMPRESSED = 0
BLOCK_MODE_RAW = 1
LEVEL_PRESETS = {
    "fast": {"window_size": 1024, "lookahead_size": 16, "max_chain": 24},
    "balanced": {"window_size": 2048, "lookahead_size": 32, "max_chain": 64},
    "max": {"window_size": 4096, "lookahead_size": 64, "max_chain": 128},
}


@dataclass(frozen=True)
class StreamEncoded:
    code_lengths: List[int]
    payload: bytes


def _encode_stream(symbols: List[int]) -> StreamEncoded:
    if not symbols:
        return StreamEncoded(code_lengths=[], payload=b"")

    alphabet_size = max(symbols) + 1
    freq = [0] * alphabet_size
    for s in symbols:
        freq[s] += 1

    code_lengths = build_code_lengths(freq)
    payload = encode_symbols(symbols, code_lengths)
    return StreamEncoded(code_lengths=code_lengths, payload=payload)


def _write_stream(stream: BinaryIO, encoded: StreamEncoded) -> None:
    write_u16(stream, len(encoded.code_lengths))
    if encoded.code_lengths:
        stream.write(bytes(encoded.code_lengths))
    write_u32(stream, len(encoded.payload))
    stream.write(encoded.payload)


def _read_stream(stream: BinaryIO) -> StreamEncoded:
    alphabet_size = read_u16(stream)
    code_lengths = list(stream.read(alphabet_size))
    if len(code_lengths) != alphabet_size:
        raise FormatError("unexpected EOF while reading code lengths")
    payload_size = read_u32(stream)
    payload = stream.read(payload_size)
    if len(payload) != payload_size:
        raise FormatError("unexpected EOF while reading encoded stream payload")
    return StreamEncoded(code_lengths=code_lengths, payload=payload)


def _compress_block(data: bytes, config: LZ77Config) -> bytes:
    tokens = tokenize(data, config)

    tags: List[int] = []
    literals: List[int] = []
    lengths: List[int] = []
    distances: List[int] = []

    for token in tokens:
        if token.kind == "literal":
            tags.append(0)
            if token.literal is None:
                raise CodecError("literal token missing value")
            literals.append(token.literal)
        elif token.kind == "match":
            tags.append(1)
            if token.length is None or token.distance is None:
                raise CodecError("match token missing length/distance")
            lengths.append(token.length - config.min_match)
            distances.append(token.distance - 1)
        else:
            raise CodecError(f"unknown token kind: {token.kind}")

    tags_encoded = _encode_stream(tags)
    literals_encoded = _encode_stream(literals)
    lengths_encoded = _encode_stream(lengths)
    distances_encoded = _encode_stream(distances)

    out = bytearray()
    out += len(data).to_bytes(4, "little")
    out += len(tokens).to_bytes(4, "little")
    out += len(literals).to_bytes(4, "little")
    out += len(lengths).to_bytes(4, "little")

    import io

    with io.BytesIO() as block_io:
        _write_stream(block_io, tags_encoded)
        _write_stream(block_io, literals_encoded)
        _write_stream(block_io, lengths_encoded)
        _write_stream(block_io, distances_encoded)
        out += block_io.getvalue()

    return bytes(out)


def _decompress_block(blob: bytes, config: LZ77Config) -> bytes:
    import io

    stream = io.BytesIO(blob)
    block_size = read_u32(stream)
    token_count = read_u32(stream)
    literal_count = read_u32(stream)
    match_count = read_u32(stream)

    tags_encoded = _read_stream(stream)
    literals_encoded = _read_stream(stream)
    lengths_encoded = _read_stream(stream)
    distances_encoded = _read_stream(stream)

    if stream.read(1):
        raise CodecError("unexpected trailing bytes in block")

    tags = decode_symbols(tags_encoded.payload, tags_encoded.code_lengths, token_count)
    literals = decode_symbols(literals_encoded.payload, literals_encoded.code_lengths, literal_count)
    lengths = decode_symbols(lengths_encoded.payload, lengths_encoded.code_lengths, match_count)
    distances = decode_symbols(distances_encoded.payload, distances_encoded.code_lengths, match_count)

    tokens: List[Token] = []
    lit_idx = 0
    match_idx = 0

    for tag in tags:
        if tag == 0:
            if lit_idx >= len(literals):
                raise CodecError("literal stream shorter than tags imply")
            tokens.append(Token(kind="literal", literal=literals[lit_idx]))
            lit_idx += 1
        elif tag == 1:
            if match_idx >= len(lengths) or match_idx >= len(distances):
                raise CodecError("match streams shorter than tags imply")
            tokens.append(
                Token(
                    kind="match",
                    length=lengths[match_idx] + config.min_match,
                    distance=distances[match_idx] + 1,
                )
            )
            match_idx += 1
        else:
            raise CodecError(f"invalid tag value: {tag}")

    if lit_idx != literal_count or match_idx != match_count:
        raise CodecError("tag and payload stream counts do not align")

    data = detokenize(tokens)
    if len(data) != block_size:
        raise CodecError("decompressed block size does not match metadata")

    return data


def _select_block_payload(chunk: bytes, config: LZ77Config) -> tuple[int, bytes]:
    compressed_blob = _compress_block(chunk, config)
    if len(compressed_blob) < len(chunk):
        return BLOCK_MODE_COMPRESSED, compressed_blob
    return BLOCK_MODE_RAW, chunk


def _atomic_temp_path(final_path: Path) -> Path:
    final_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        prefix=f"{final_path.name}.",
        suffix=".tmp",
        dir=final_path.parent,
        delete=False,
    ) as tmp:
        return Path(tmp.name)


def resolve_level_settings(
    *,
    level: str,
    window_size: int | None = None,
    lookahead_size: int | None = None,
    max_chain: int | None = None,
) -> tuple[int, int, int]:
    preset = LEVEL_PRESETS.get(level)
    if preset is None:
        valid = ", ".join(sorted(LEVEL_PRESETS))
        raise CodecError(f"invalid level '{level}', expected one of: {valid}")

    resolved_window = window_size if window_size is not None else int(preset["window_size"])
    resolved_lookahead = lookahead_size if lookahead_size is not None else int(preset["lookahead_size"])
    resolved_chain = max_chain if max_chain is not None else int(preset["max_chain"])
    return resolved_window, resolved_lookahead, resolved_chain


def compress_file(
    input_path: str | Path,
    output_path: str | Path,
    *,
    block_size: int = 65536,
    level: str = "balanced",
    window_size: int | None = None,
    lookahead_size: int | None = None,
    max_chain: int | None = None,
    workers: int = 1,
) -> None:
    if block_size <= 0:
        raise CodecError("block_size must be > 0")
    if workers <= 0:
        raise CodecError("workers must be > 0")

    resolved_window_size, resolved_lookahead_size, resolved_max_chain = resolve_level_settings(
        level=level,
        window_size=window_size,
        lookahead_size=lookahead_size,
        max_chain=max_chain,
    )

    config = LZ77Config(
        window_size=resolved_window_size,
        lookahead_size=resolved_lookahead_size,
        max_chain=resolved_max_chain,
    )

    in_path = Path(input_path)
    out_path = Path(output_path)
    tmp_path = _atomic_temp_path(out_path)

    crc32 = 0
    original_size = 0
    block_count = 0

    try:
        with in_path.open("rb") as src, tmp_path.open("wb") as dst:
            placeholder = Header(
                block_size=block_size,
                window_size=resolved_window_size,
                lookahead_size=resolved_lookahead_size,
                original_size=0,
                crc32=0,
                num_blocks=0,
            )
            write_header(dst, placeholder)

            if workers == 1:
                while True:
                    chunk = src.read(block_size)
                    if not chunk:
                        break
                    original_size += len(chunk)
                    crc32 = binascii.crc32(chunk, crc32)

                    block_mode, block_blob = _select_block_payload(chunk, config)
                    write_u32(dst, len(block_blob) + 1)
                    dst.write(bytes([block_mode]))
                    dst.write(block_blob)
                    block_count += 1
            else:
                pending: dict[int, Future[tuple[int, bytes]]] = {}
                next_submit = 0
                next_write = 0
                max_pending = workers * 2

                with ThreadPoolExecutor(max_workers=workers) as executor:
                    while True:
                        chunk = src.read(block_size)
                        if not chunk:
                            break
                        original_size += len(chunk)
                        crc32 = binascii.crc32(chunk, crc32)
                        pending[next_submit] = executor.submit(_select_block_payload, chunk, config)
                        next_submit += 1

                        if len(pending) >= max_pending:
                            block_mode, block_blob = pending.pop(next_write).result()
                            write_u32(dst, len(block_blob) + 1)
                            dst.write(bytes([block_mode]))
                            dst.write(block_blob)
                            next_write += 1
                            block_count += 1
                            while next_write in pending and pending[next_write].done():
                                block_mode, block_blob = pending.pop(next_write).result()
                                write_u32(dst, len(block_blob) + 1)
                                dst.write(bytes([block_mode]))
                                dst.write(block_blob)
                                next_write += 1
                                block_count += 1

                    while next_write < next_submit:
                        block_mode, block_blob = pending.pop(next_write).result()
                        write_u32(dst, len(block_blob) + 1)
                        dst.write(bytes([block_mode]))
                        dst.write(block_blob)
                        next_write += 1
                        block_count += 1

            final_header = Header(
                block_size=block_size,
                window_size=resolved_window_size,
                lookahead_size=resolved_lookahead_size,
                original_size=original_size,
                crc32=crc32 & 0xFFFFFFFF,
                num_blocks=block_count,
            )
            dst.seek(0)
            write_header(dst, final_header)

        os.replace(tmp_path, out_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def decompress_file(input_path: str | Path, output_path: str | Path) -> None:
    in_path = Path(input_path)
    out_path = Path(output_path)
    tmp_path = _atomic_temp_path(out_path)

    try:
        with in_path.open("rb") as src, tmp_path.open("wb") as dst:
            header = read_header(src)
            config = LZ77Config(window_size=header.window_size, lookahead_size=header.lookahead_size)

            actual_crc = 0
            actual_size = 0

            for _ in range(header.num_blocks):
                block_blob_size = read_u32(src)
                block_blob = src.read(block_blob_size)
                if len(block_blob) != block_blob_size:
                    raise FormatError("unexpected EOF while reading block payload")

                if not block_blob:
                    raise FormatError("empty block payload")

                block_mode = block_blob[0]
                payload = block_blob[1:]
                if block_mode == BLOCK_MODE_COMPRESSED:
                    block_data = _decompress_block(payload, config)
                elif block_mode == BLOCK_MODE_RAW:
                    if len(payload) > header.block_size:
                        raise FormatError("raw block larger than configured block_size")
                    block_data = payload
                else:
                    raise FormatError(f"unsupported block mode: {block_mode}")

                dst.write(block_data)
                actual_size += len(block_data)
                actual_crc = binascii.crc32(block_data, actual_crc)

            if src.read(1):
                raise FormatError("unexpected trailing bytes after final block")

            if actual_size != header.original_size:
                raise CodecError(
                    f"size mismatch after decompression: expected {header.original_size}, got {actual_size}"
                )

            actual_crc &= 0xFFFFFFFF
            if actual_crc != header.crc32:
                raise CodecError(f"CRC mismatch: expected {header.crc32:#010x}, got {actual_crc:#010x}")

        os.replace(tmp_path, out_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def read_file_info(input_path: str | Path) -> Header:
    in_path = Path(input_path)
    with in_path.open("rb") as src:
        return read_header(src)


def safe_compress(*args, **kwargs) -> int:
    try:
        compress_file(*args, **kwargs)
    except (OSError, FormatError, CodecError, HuffmanError, LZ77Error, OverflowError) as exc:
        raise CodecError(str(exc)) from exc
    return 0


def safe_decompress(*args, **kwargs) -> int:
    try:
        decompress_file(*args, **kwargs)
    except (OSError, FormatError, CodecError, HuffmanError, LZ77Error, OverflowError) as exc:
        raise CodecError(str(exc)) from exc
    return 0
