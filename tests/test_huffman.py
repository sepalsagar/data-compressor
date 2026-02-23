from compressor.huffman import build_code_lengths, decode_symbols, encode_symbols


def test_huffman_round_trip():
    symbols = [1, 2, 3, 3, 3, 2, 1, 0, 0, 0, 0]
    freq = [0] * (max(symbols) + 1)
    for s in symbols:
        freq[s] += 1

    lengths = build_code_lengths(freq)
    payload = encode_symbols(symbols, lengths)
    out = decode_symbols(payload, lengths, len(symbols))

    assert out == symbols


def test_huffman_single_symbol():
    symbols = [7] * 25
    freq = [0] * 8
    freq[7] = 25
    lengths = build_code_lengths(freq)
    payload = encode_symbols(symbols, lengths)
    out = decode_symbols(payload, lengths, len(symbols))
    assert out == symbols
