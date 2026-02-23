# Benchmark Report

## Detailed

| file | level | max_chain | original | compressed | ratio | compress_s | decompress_s |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| sample.bin | fast | 8 | 8192 | 1077 | 0.131 | 0.0168 | 0.0075 |
| sample.bin | fast | 64 | 8192 | 1077 | 0.131 | 0.0225 | 0.0071 |
| sample.bin | balanced | 8 | 8192 | 1000 | 0.122 | 0.0184 | 0.0176 |
| sample.bin | balanced | 64 | 8192 | 1000 | 0.122 | 0.0143 | 0.0065 |
| sample.json | fast | 8 | 287 | 322 | 1.122 | 0.0023 | 0.0027 |
| sample.json | fast | 64 | 287 | 322 | 1.122 | 0.0025 | 0.0023 |
| sample.json | balanced | 8 | 287 | 322 | 1.122 | 0.0021 | 0.0022 |
| sample.json | balanced | 64 | 287 | 322 | 1.122 | 0.0024 | 0.0029 |
| sample.log | fast | 8 | 300 | 335 | 1.117 | 0.0021 | 0.0023 |
| sample.log | fast | 64 | 300 | 335 | 1.117 | 0.0023 | 0.0025 |
| sample.log | balanced | 8 | 300 | 335 | 1.117 | 0.0032 | 0.0026 |
| sample.log | balanced | 64 | 300 | 335 | 1.117 | 0.0022 | 0.0024 |
| sample.txt | fast | 8 | 281 | 316 | 1.125 | 0.0026 | 0.0029 |
| sample.txt | fast | 64 | 281 | 316 | 1.125 | 0.0021 | 0.0024 |
| sample.txt | balanced | 8 | 281 | 316 | 1.125 | 0.0023 | 0.0024 |
| sample.txt | balanced | 64 | 281 | 316 | 1.125 | 0.0030 | 0.0026 |

## Summary

| summary_file | best_ratio_profile | best_ratio | fastest_compress_profile | compress_s | fastest_decompress_profile | decompress_s |
| --- | --- | ---: | --- | ---: | --- | ---: |
| sample.bin | balanced:chain8 | 0.122 | balanced:chain64 | 0.0143 | balanced:chain64 | 0.0065 |
| sample.json | fast:chain8 | 1.122 | balanced:chain8 | 0.0021 | balanced:chain8 | 0.0022 |
| sample.log | fast:chain8 | 1.117 | fast:chain8 | 0.0021 | fast:chain8 | 0.0023 |
| sample.txt | fast:chain8 | 1.125 | fast:chain64 | 0.0021 | fast:chain64 | 0.0024 |
