# Developer Notes

## Design Overview

The compressor uses a deterministic two-stage pipeline:
1. LZ77 tokenization with configurable `window_size`, `lookahead_size`, `min_match=3`.
2. Canonical Huffman coding on four sub-streams per block:
- tags (`literal` vs `match`)
- literal byte values
- match lengths (offset by `min_match`)
- match distances (offset by 1)

Block framing enables streaming I/O and bounded memory usage.
Each block can be stored in `compressed` mode or `raw` mode to avoid negative compression on tiny/incompressible data.
Compression exposes presets (`fast`, `balanced`, `max`) that tune LZ77 window/lookahead/max_chain.
Compression and decompression outputs are written atomically via temporary sibling files and `os.replace`.
Compression supports parallel block encoding with bounded in-flight task buffering.

## Determinism

Deterministic behavior is enforced by:
- deterministic LZ77 tie-break (`longest match`, then `smallest distance`)
- canonical Huffman code generation
- fixed little-endian serialization

## Complexity Hotspots

- LZ77 search uses a bounded hash-chain matcher; compression is faster but still heuristic and not globally optimal.
- Per-block Huffman table storage is simple but not compact.
- Decoder copies match bytes one-by-one to safely support overlap.

## Error Model

User-facing errors are raised for malformed data and integrity issues.
Core checks include:
- schema and EOF checks at every binary parse boundary
- stream count alignment checks
- reconstructed block-size checks
- final file size + CRC verification

## Potential Improvements

1. Faster LZ match finder (hash chains, binary trees, suffix arrays).
2. DEFLATE-style length/distance symbolization with extra bits.
3. Block-to-block dictionary carry for better ratio on large structured data.
4. Optional compression levels tuning window/lookahead/heuristics.
5. Optional multi-threaded block compression.
