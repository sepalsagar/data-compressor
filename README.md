# Data Compressor

A lossless, block-based data compressor/decompressor implemented in Python 3.11+.

Pipeline:
- LZ77 tokenization (`literal` and `match(length, distance)` tokens)
- Canonical Huffman coding over token sub-streams

## CLI

Compress:

```bash
python -m compressor compress <input> <output>
```

Decompress:

```bash
python -m compressor decompress <input> <output>
```

Read metadata:

```bash
python -m compressor info <file>
```

Optional compression settings:

```bash
python -m compressor compress input.bin output.dcmp --level balanced --block-size 65536 --workers 4
```

Levels:
- `fast`: smaller search window/lookahead, faster compression
- `balanced`: default tradeoff
- `max`: larger search window/lookahead, better ratio but slower

You can still override preset internals directly:

```bash
python -m compressor compress input.bin output.dcmp --level fast --window-size 3000 --lookahead-size 40 --max-chain 96
```

`--workers` controls parallel block compression. Use `1` for strictly single-threaded mode.

## Custom File Format

Header layout (`<4sBBIHHQII`, little-endian):
- `magic` (4 bytes): `DCMP`
- `version` (1 byte): `1`
- `flags` (1 byte): currently `0`
- `block_size` (u32)
- `window_size` (u16)
- `lookahead_size` (u16)
- `original_size` (u64)
- `crc32` (u32)
- `num_blocks` (u32)

Then `num_blocks` block records:
- `block_blob_size` (u32)
- `block_mode` (u8): `0=compressed`, `1=raw`
- `block_payload` bytes

For `block_mode=0`, block payload contains:
- `block_size` (u32 uncompressed bytes)
- `token_count` (u32)
- `literal_count` (u32)
- `match_count` (u32)
- 4 encoded streams: tags, literals, lengths, distances

For `block_mode=1`, block payload is the raw block bytes.

Each encoded stream contains:
- `alphabet_size` (u16)
- `code_lengths` (`alphabet_size` bytes)
- `payload_size` (u32)
- `payload` bytes (bit-packed canonical Huffman payload)

## Validation and Safety

Decompression fails with clear errors for:
- bad magic
- unsupported version
- truncated block/payload
- invalid token/tag shapes
- unexpected trailing bytes
- size mismatch
- CRC mismatch

Writes are atomic for both compression and decompression: output files are written to a temporary sibling file and replaced only on success.

## Testing

Run:

```bash
python -m pytest -q
```

Coverage includes:
- bit I/O
- Huffman encode/decode
- LZ77 tokenize/detokenize
- round-trip tests on empty/tiny/random/repetitive/binary data
- corruption tests (bad magic, truncated, tampered CRC)
- randomized property-style round-trips

## Benchmark

Run:

```bash
python bench/benchmark.py --corpus bench/corpus
```

Multiple levels in one run:

```bash
python bench/benchmark.py --corpus bench/corpus --levels fast balanced max
```

Sweep hash-chain depth:

```bash
python bench/benchmark.py --corpus bench/corpus --levels balanced --max-chain-sweep 8 24 64 128
```

Export detailed and summary results:

```bash
python bench/benchmark.py --corpus bench/corpus --levels fast balanced max --csv bench/results/detailed.csv --summary-csv bench/results/summary.csv
```

Export JSON results:

```bash
python bench/benchmark.py --corpus bench/corpus --levels fast balanced max --json bench/results/detailed.json --summary-json bench/results/summary.json
```

Export a Markdown report:

```bash
python bench/benchmark.py --corpus bench/corpus --levels fast balanced --max-chain-sweep 8 64 --markdown bench/results/report.md
```

CI-friendly quiet run (no console tables):

```bash
python bench/benchmark.py --corpus bench/corpus --levels balanced --max-chain-sweep 8 64 --quiet --summary-json bench/results/ci-summary.json
```

Benchmark workers:

```bash
python bench/benchmark.py --corpus bench/corpus --levels balanced --workers 4
```

It prints:
- original bytes
- compressed bytes
- ratio
- compress time
- decompress time
- and a per-file summary with best ratio + fastest profile (`level:chainX`)

## Limitations

- Block-local dictionary only (no cross-block matches).
- Hash-chain LZ77 matcher with bounded candidate traversal; faster than naive search but still a heuristic.
- Huffman tables are stored per block per stream; raw fallback avoids worst-case expansion but still adds header overhead.


`--max-chain` controls how many hash-chain candidates are checked per position (higher can improve ratio, lower can improve speed).
