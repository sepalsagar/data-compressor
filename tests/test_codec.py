import os
import random
from pathlib import Path

import pytest

from compressor.codec import CodecError, compress_file, decompress_file, resolve_level_settings
from compressor.file_format import HEADER_STRUCT


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"a",
        b"hello world" * 64,
        bytes(range(256)) * 4,
        os.urandom(2048),
        b"{\"k\":\"v\"}\n" * 512,
    ],
)
def test_round_trip_payloads(tmp_path: Path, payload: bytes):
    src = tmp_path / "input.bin"
    comp = tmp_path / "input.dcmp"
    out = tmp_path / "output.bin"

    src.write_bytes(payload)
    compress_file(src, comp, block_size=1024, window_size=512, lookahead_size=32)
    decompress_file(comp, out)

    assert out.read_bytes() == payload


def test_property_style_random_round_trip(tmp_path: Path):
    rng = random.Random(1337)
    for i in range(30):
        size = rng.randint(0, 6000)
        payload = bytes(rng.randrange(0, 256) for _ in range(size))
        src = tmp_path / f"random_{i}.bin"
        comp = tmp_path / f"random_{i}.dcmp"
        out = tmp_path / f"random_{i}.out"
        src.write_bytes(payload)
        compress_file(src, comp, block_size=2048, window_size=1024, lookahead_size=24)
        decompress_file(comp, out)
        assert out.read_bytes() == payload


def test_text_compresses_reasonably(tmp_path: Path):
    payload = ("ERROR user_id=123 action=login status=ok\n" * 4000).encode("utf-8")
    src = tmp_path / "log.txt"
    comp = tmp_path / "log.dcmp"
    out = tmp_path / "log.out"

    src.write_bytes(payload)
    compress_file(src, comp, block_size=4096, window_size=2048, lookahead_size=32)
    decompress_file(comp, out)

    assert out.read_bytes() == payload
    assert comp.stat().st_size < src.stat().st_size


def test_binary_safety_round_trip(tmp_path: Path):
    payload = os.urandom(20000)
    src = tmp_path / "random.bin"
    comp = tmp_path / "random.dcmp"
    out = tmp_path / "random.out"

    src.write_bytes(payload)
    compress_file(src, comp)
    decompress_file(comp, out)

    assert out.read_bytes() == payload


def test_corrupt_file_raises(tmp_path: Path):
    src = tmp_path / "a.bin"
    comp = tmp_path / "a.dcmp"
    out = tmp_path / "a.out"

    src.write_bytes(b"abcabcabcabc")
    compress_file(src, comp)

    blob = bytearray(comp.read_bytes())
    blob[0:4] = b"NOPE"
    bad = tmp_path / "bad_magic.dcmp"
    bad.write_bytes(blob)

    with pytest.raises(Exception):
        decompress_file(bad, out)


def test_crc_mismatch_raises(tmp_path: Path):
    src = tmp_path / "b.bin"
    comp = tmp_path / "b.dcmp"
    out = tmp_path / "b.out"

    src.write_bytes(b"some data" * 100)
    compress_file(src, comp)

    blob = bytearray(comp.read_bytes())
    blob[-1] ^= 0xFF
    tampered = tmp_path / "tampered.dcmp"
    tampered.write_bytes(blob)

    with pytest.raises((CodecError, Exception)):
        decompress_file(tampered, out)


def test_tiny_file_uses_raw_block_mode(tmp_path: Path):
    src = tmp_path / "tiny.bin"
    comp = tmp_path / "tiny.dcmp"
    out = tmp_path / "tiny.out"
    src.write_bytes(b"x")

    compress_file(src, comp)
    blob = comp.read_bytes()

    mode_index = HEADER_STRUCT.size + 4
    assert blob[mode_index] == 1

    decompress_file(comp, out)
    assert out.read_bytes() == b"x"


def test_invalid_block_mode_raises(tmp_path: Path):
    src = tmp_path / "mode.bin"
    comp = tmp_path / "mode.dcmp"
    out = tmp_path / "mode.out"
    src.write_bytes(b"abcde")
    compress_file(src, comp)

    blob = bytearray(comp.read_bytes())
    mode_index = HEADER_STRUCT.size + 4
    blob[mode_index] = 99
    bad = tmp_path / "mode_bad.dcmp"
    bad.write_bytes(blob)

    with pytest.raises(Exception):
        decompress_file(bad, out)


@pytest.mark.parametrize("level", ["fast", "balanced", "max"])
def test_level_round_trip(tmp_path: Path, level: str):
    payload = (b"abc123-" * 700) + os.urandom(512)
    src = tmp_path / f"{level}.bin"
    comp = tmp_path / f"{level}.dcmp"
    out = tmp_path / f"{level}.out"
    src.write_bytes(payload)

    compress_file(src, comp, level=level)
    decompress_file(comp, out)
    assert out.read_bytes() == payload


def test_invalid_level_raises(tmp_path: Path):
    src = tmp_path / "in.bin"
    comp = tmp_path / "out.dcmp"
    src.write_bytes(b"abc")
    with pytest.raises(CodecError):
        compress_file(src, comp, level="ultra")


def test_level_overrides_are_applied():
    window, lookahead, max_chain = resolve_level_settings(
        level="fast",
        window_size=3000,
        lookahead_size=40,
        max_chain=99,
    )
    assert window == 3000
    assert lookahead == 40
    assert max_chain == 99


def test_default_level_settings_include_max_chain():
    _, _, max_chain = resolve_level_settings(level="balanced")
    assert max_chain == 64


def test_invalid_max_chain_raises(tmp_path: Path):
    src = tmp_path / "badchain.bin"
    comp = tmp_path / "badchain.dcmp"
    src.write_bytes(b"abcabcabc")
    with pytest.raises(Exception):
        compress_file(src, comp, max_chain=0)


def test_invalid_workers_raises(tmp_path: Path):
    src = tmp_path / "workers.bin"
    comp = tmp_path / "workers.dcmp"
    src.write_bytes(b"abcabcabc")
    with pytest.raises(CodecError):
        compress_file(src, comp, workers=0)


def test_parallel_workers_round_trip(tmp_path: Path):
    payload = (b"repeat-me-" * 3000) + os.urandom(4096)
    src = tmp_path / "par_in.bin"
    comp = tmp_path / "par_out.dcmp"
    out = tmp_path / "par_dec.bin"
    src.write_bytes(payload)

    compress_file(src, comp, workers=4, block_size=4096)
    decompress_file(comp, out)
    assert out.read_bytes() == payload


def test_decompress_failure_keeps_existing_output(tmp_path: Path):
    src = tmp_path / "good.bin"
    comp = tmp_path / "good.dcmp"
    out = tmp_path / "out.bin"
    src.write_bytes(b"safe-data" * 32)
    compress_file(src, comp)
    out.write_bytes(b"existing-content")

    tampered = bytearray(comp.read_bytes())
    tampered[-1] ^= 0xFF
    bad = tmp_path / "bad.dcmp"
    bad.write_bytes(tampered)

    with pytest.raises(Exception):
        decompress_file(bad, out)

    assert out.read_bytes() == b"existing-content"
