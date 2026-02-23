import pytest
from pathlib import Path

from compressor.codec import compress_file, decompress_file


def test_truncated_stream_fails(tmp_path: Path):
    src = tmp_path / "x.bin"
    comp = tmp_path / "x.dcmp"
    out = tmp_path / "x.out"

    src.write_bytes(b"z" * 5000)
    compress_file(src, comp)

    blob = comp.read_bytes()
    truncated = tmp_path / "x_truncated.dcmp"
    truncated.write_bytes(blob[:-7])

    with pytest.raises(Exception):
        decompress_file(truncated, out)
