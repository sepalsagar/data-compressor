from compressor.bitio import BitReader, BitWriter


def test_bit_round_trip():
    writer = BitWriter()
    writer.write(0b101, 3)
    writer.write(0b11, 2)
    writer.write(0b11110000, 8)
    data = writer.to_bytes()

    reader = BitReader(data)
    assert reader.read(3) == 0b101
    assert reader.read(2) == 0b11
    assert reader.read(8) == 0b11110000


def test_bit_reader_eof_after_byte_boundary():
    writer = BitWriter()
    writer.write(0b1, 1)
    data = writer.to_bytes()
    reader = BitReader(data)
    assert reader.read(1) == 1
    assert reader.read(7) == 0  # padded bits
    try:
        reader.read(1)
        assert False, "expected EOFError"
    except EOFError:
        pass
