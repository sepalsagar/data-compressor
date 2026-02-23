from compressor.lz77 import LZ77Config, detokenize, tokenize


def test_lz77_round_trip():
    data = b"abcabcabcabcxyzxyzxyz"
    config = LZ77Config(window_size=64, lookahead_size=16)
    tokens = tokenize(data, config)
    out = detokenize(tokens)
    assert out == data


def test_lz77_handles_randomish_data():
    data = bytes(range(256))
    config = LZ77Config(window_size=64, lookahead_size=16)
    tokens = tokenize(data, config)
    out = detokenize(tokens)
    assert out == data
