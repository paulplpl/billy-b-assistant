import pytest


def test_timestamp_buffer_orders_bounds_and_clears(isolated):
    b = isolated.load("sendspin_buffer").TimestampedPCMBuffer(max_bytes=12, max_late_us=10)
    assert b.push(40, b"abcd", 0)
    assert b.push(20, b"efgh", 0)
    assert b.push(30, b"ijkl", 0)
    assert not b.push(50, b"mnop", 0)
    assert b.pop_due(19) is None
    assert b.pop_due(20) == (20, b"efgh")
    assert b.pop_due(30) == (30, b"ijkl")
    assert b.pop_due(51) is None
    assert b.size == 0 and b.dropped == 2
    assert b.push(60, b"abcd", 51)
    b.clear()
    assert b.size == 0 and b.pop_due(60) is None


def test_invalid_and_late_packets(isolated):
    b = isolated.load("sendspin_buffer").TimestampedPCMBuffer(max_late_us=10)
    with pytest.raises(ValueError):
        b.push(0, b"x", 0)
    assert not b.push(0, b"abcd", 11)
