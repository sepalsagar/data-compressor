from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from compressor.codec import LEVEL_PRESETS, compress_file, decompress_file


def benchmark_file(
    path: Path,
    out_dir: Path,
    level: str,
    max_chain: int | None,
    workers: int,
) -> dict[str, float | int | str]:
    chain_label = str(max_chain) if max_chain is not None else "preset"
    comp_path = out_dir / f"{path.name}.{level}.chain{chain_label}.dcmp"
    dec_path = out_dir / f"{path.name}.{level}.chain{chain_label}.out"

    start = time.perf_counter()
    compress_file(path, comp_path, level=level, max_chain=max_chain, workers=workers)
    compress_time = time.perf_counter() - start

    start = time.perf_counter()
    decompress_file(comp_path, dec_path)
    decompress_time = time.perf_counter() - start

    original = path.stat().st_size
    compressed = comp_path.stat().st_size
    ratio = compressed / original if original else 1.0

    if dec_path.read_bytes() != path.read_bytes():
        raise RuntimeError(f"round-trip mismatch for {path}")

    return {
        "file": path.name,
        "level": level,
        "max_chain": chain_label,
        "workers": workers,
        "original": original,
        "compressed": compressed,
        "ratio": ratio,
        "compress_time": compress_time,
        "decompress_time": decompress_time,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark compressor on a corpus")
    parser.add_argument("--corpus", default="bench/corpus", help="Directory containing files to benchmark")
    parser.add_argument("--out", default="bench/.out", help="Directory for temporary outputs")
    parser.add_argument(
        "--levels",
        nargs="+",
        default=["balanced"],
        choices=sorted(LEVEL_PRESETS),
        help="Compression level(s) to benchmark",
    )
    parser.add_argument("--max-chain", type=int, help="Override max_chain for all runs")
    parser.add_argument("--max-chain-sweep", nargs="+", type=int, help="Benchmark multiple max_chain values")
    parser.add_argument("--workers", type=int, default=1, help="Compression worker threads")
    parser.add_argument("--csv", help="Optional path to write detailed benchmark rows as CSV")
    parser.add_argument("--summary-csv", help="Optional path to write summary rows as CSV")
    parser.add_argument("--json", help="Optional path to write detailed benchmark rows as JSON")
    parser.add_argument("--summary-json", help="Optional path to write summary rows as JSON")
    parser.add_argument("--markdown", help="Optional path to write benchmark report as Markdown")
    parser.add_argument("--quiet", action="store_true", help="Suppress console table output")
    args = parser.parse_args()
    if args.max_chain is not None and args.max_chain_sweep:
        raise RuntimeError("use either --max-chain or --max-chain-sweep, not both")
    if args.workers <= 0:
        raise RuntimeError("--workers must be > 0")

    corpus_dir = Path(args.corpus)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    files = [p for p in corpus_dir.iterdir() if p.is_file() and not p.name.endswith(".dcmp")]
    if not files:
        raise RuntimeError(f"no files found in {corpus_dir}")

    chain_values: list[int | None]
    if args.max_chain_sweep:
        chain_values = args.max_chain_sweep
    else:
        chain_values = [args.max_chain]

    if not args.quiet:
        print("file\tlevel\tmax_chain\tworkers\toriginal\tcompressed\tratio\tcompress_s\tdecompress_s")
    all_rows: list[dict[str, float | int | str]] = []
    rows_by_file: dict[str, list[dict[str, float | int | str]]] = {}
    for f in sorted(files):
        file_rows: list[dict[str, float | int | str]] = []
        for level in args.levels:
            for max_chain in chain_values:
                row = benchmark_file(f, out_dir, level, max_chain, args.workers)
                file_rows.append(row)
                all_rows.append(row)
                if not args.quiet:
                    print(
                        f"{row['file']}\t{row['level']}\t{row['max_chain']}\t{row['workers']}\t"
                        f"{row['original']}\t{row['compressed']}\t"
                        f"{row['ratio']:.3f}\t{row['compress_time']:.4f}\t{row['decompress_time']:.4f}"
                    )
        rows_by_file[f.name] = file_rows

    if not args.quiet:
        print()
        print(
            "summary_file\tbest_ratio_profile\tbest_ratio\t"
            "fastest_compress_profile\tcompress_s\tfastest_decompress_profile\tdecompress_s"
        )
    summary_rows: list[dict[str, float | str]] = []
    for file_name in sorted(rows_by_file):
        candidates = rows_by_file[file_name]
        best_ratio = min(candidates, key=lambda r: float(r["ratio"]))
        fastest_compress = min(candidates, key=lambda r: float(r["compress_time"]))
        fastest_decompress = min(candidates, key=lambda r: float(r["decompress_time"]))
        best_ratio_profile = f"{best_ratio['level']}:chain{best_ratio['max_chain']}:w{best_ratio['workers']}"
        fastest_compress_profile = (
            f"{fastest_compress['level']}:chain{fastest_compress['max_chain']}:w{fastest_compress['workers']}"
        )
        fastest_decompress_profile = (
            f"{fastest_decompress['level']}:chain{fastest_decompress['max_chain']}:w{fastest_decompress['workers']}"
        )
        summary_row = {
            "summary_file": file_name,
            "best_ratio_profile": best_ratio_profile,
            "best_ratio": float(best_ratio["ratio"]),
            "fastest_compress_profile": fastest_compress_profile,
            "compress_s": float(fastest_compress["compress_time"]),
            "fastest_decompress_profile": fastest_decompress_profile,
            "decompress_s": float(fastest_decompress["decompress_time"]),
        }
        summary_rows.append(summary_row)
        if not args.quiet:
            print(
                f"{file_name}\t{best_ratio_profile}\t{best_ratio['ratio']:.3f}\t"
                f"{fastest_compress_profile}\t{fastest_compress['compress_time']:.4f}\t"
                f"{fastest_decompress_profile}\t{fastest_decompress['decompress_time']:.4f}"
            )

    if args.csv:
        csv_path = Path(args.csv)
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(
                fh,
                fieldnames=[
                    "file",
                    "level",
                    "max_chain",
                    "workers",
                    "original",
                    "compressed",
                    "ratio",
                    "compress_time",
                    "decompress_time",
                ],
            )
            writer.writeheader()
            writer.writerows(all_rows)

    if args.summary_csv:
        summary_path = Path(args.summary_csv)
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        with summary_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(
                fh,
                fieldnames=[
                    "summary_file",
                    "best_ratio_profile",
                    "best_ratio",
                    "fastest_compress_profile",
                    "compress_s",
                    "fastest_decompress_profile",
                    "decompress_s",
                ],
            )
            writer.writeheader()
            writer.writerows(summary_rows)

    if args.json:
        json_path = Path(args.json)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        with json_path.open("w", encoding="utf-8") as fh:
            json.dump(all_rows, fh, indent=2)

    if args.summary_json:
        summary_json_path = Path(args.summary_json)
        summary_json_path.parent.mkdir(parents=True, exist_ok=True)
        with summary_json_path.open("w", encoding="utf-8") as fh:
            json.dump(summary_rows, fh, indent=2)

    if args.markdown:
        markdown_path = Path(args.markdown)
        markdown_path.parent.mkdir(parents=True, exist_ok=True)
        lines: list[str] = []
        lines.append("# Benchmark Report")
        lines.append("")
        lines.append("## Detailed")
        lines.append("")
        lines.append("| file | level | max_chain | workers | original | compressed | ratio | compress_s | decompress_s |")
        lines.append("| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |")
        for row in all_rows:
            lines.append(
                f"| {row['file']} | {row['level']} | {row['max_chain']} | {row['workers']} | "
                f"{row['original']} | {row['compressed']} | "
                f"{float(row['ratio']):.3f} | {float(row['compress_time']):.4f} | {float(row['decompress_time']):.4f} |"
            )
        lines.append("")
        lines.append("## Summary")
        lines.append("")
        lines.append(
            "| summary_file | best_ratio_profile | best_ratio | fastest_compress_profile | compress_s | "
            "fastest_decompress_profile | decompress_s |"
        )
        lines.append("| --- | --- | ---: | --- | ---: | --- | ---: |")
        for row in summary_rows:
            lines.append(
                f"| {row['summary_file']} | {row['best_ratio_profile']} | {float(row['best_ratio']):.3f} | "
                f"{row['fastest_compress_profile']} | {float(row['compress_s']):.4f} | "
                f"{row['fastest_decompress_profile']} | {float(row['decompress_s']):.4f} |"
            )
        lines.append("")
        markdown_path.write_text("\n".join(lines), encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
