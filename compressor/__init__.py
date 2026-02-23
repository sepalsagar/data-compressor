"""Lossless data compressor package."""

__all__ = ["compress_file", "decompress_file", "read_file_info"]

from .codec import compress_file, decompress_file, read_file_info
