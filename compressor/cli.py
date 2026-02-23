from __future__ import annotations

import argparse
import sys

from .codec import CodecError, LEVEL_PRESETS, read_file_info, safe_compress, safe_decompress


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="compressor", description="Lossless LZ77 + Huffman compressor")
    sub = parser.add_subparsers(dest="command", required=True)

    compress_parser = sub.add_parser("compress", help="Compress a file")
    compress_parser.add_argument("input")
    compress_parser.add_argument("output")
    compress_parser.add_argument("--block-size", type=int, default=65536)
    compress_parser.add_argument("--level", choices=sorted(LEVEL_PRESETS), default="balanced")
    compress_parser.add_argument("--window-size", type=int)
    compress_parser.add_argument("--lookahead-size", type=int)
    compress_parser.add_argument("--max-chain", type=int)
    compress_parser.add_argument("--workers", type=int, default=1)

    decompress_parser = sub.add_parser("decompress", help="Decompress a file")
    decompress_parser.add_argument("input")
    decompress_parser.add_argument("output")

    info_parser = sub.add_parser("info", help="Read container header metadata")
    info_parser.add_argument("input")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "compress":
            return safe_compress(
                args.input,
                args.output,
                block_size=args.block_size,
                level=args.level,
                window_size=args.window_size,
                lookahead_size=args.lookahead_size,
                max_chain=args.max_chain,
                workers=args.workers,
            )

        if args.command == "decompress":
            return safe_decompress(args.input, args.output)

        if args.command == "info":
            header = read_file_info(args.input)
            print(f"magic: DCMP")
            print(f"version: {header.version}")
            print(f"flags: {header.flags}")
            print(f"block_size: {header.block_size}")
            print(f"window_size: {header.window_size}")
            print(f"lookahead_size: {header.lookahead_size}")
            print(f"original_size: {header.original_size}")
            print(f"crc32: {header.crc32:#010x}")
            print(f"num_blocks: {header.num_blocks}")
            return 0

        parser.error("unknown command")
    except (CodecError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    return 0
