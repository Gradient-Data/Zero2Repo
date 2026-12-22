# feature: F05
"""Typed, nonstored fast values and signed date precision."""
import ipaddress
import pytest
from F05_helpers import ProbeBuilder, FAST_SOURCE


@pytest.fixture(scope="module")
def fast_probe():
    with ProbeBuilder() as builder:
        yield builder.build(FAST_SOURCE)


def test_F05_T01(fast_probe):
    rows = fast_probe.run_json(operation="values")
    assert sorted(row["key"] for row in rows) == [[0], [1], [2], [3]]
    expected = [
        dict(u=[], i=[], f=[], flag=[], text=[], bytes=[], date=[], ip=[]),
        dict(u=[0], i=[0], f=[0.0], flag=[False], text=[""], bytes=[[]], date=[0], ip=["::"]),
        dict(u=[7, 9007199254740993, 7], i=[-23, 19, -23], f=[-2.5, 8.125, -2.5],
             flag=[True, False, True], text=["MiXeD Words", "éclair", "MiXeD Words"],
             bytes=[[0, 255, 17], [42], [0, 255, 17]], date=[-8, 13, -8],
             ip=["2001:db8::7", "::ffff:192.0.2.9", "2001:db8::7"]),
        dict(u=[41], i=[-61], f=[3.75], flag=[True], text=["Last Value"],
             bytes=[[128, 0]], date=[77], ip=["2001:db8::abcd"]),
    ]
    for row in rows:
        want = expected[row["key"][0]]
        for name, values in want.items():
            got = row[name]
            if name == "ip":
                got = [int(ipaddress.IPv6Address(x)) for x in got]
                values = [int(ipaddress.IPv6Address(x)) for x in values]
            assert sorted(got) == sorted(values), (row["key"], name, got, values)


def test_F05_T02(fast_probe):
    rows = fast_probe.run_json(operation="dates")
    assert sorted(row["key"] for row in rows) == [[i] for i in range(9)]
    # Nanosecond expectations for each selected precision, independently read
    # from signed epoch durations; all accessor units are checked below.
    expected = {
        "default": [1000000000, -1000000000, 0, 0, 0, 0, 0, 0, 0],
        "seconds": [1000000000, -1000000000, 0, 0, 0, 0, 0, 0, 0],
        "millis": [1987000000, -1987000000, 999000000, -999000000, 1000000, -1000000, 0, 0, 0],
        "micros": [1987654000, -1987654000, 999999000, -999999000, 1000000, -1000000, 0, 0, 0],
        "nanos": [1987654321, -1987654321, 999999999, -999999999, 1000001, -1000001, 999, -999, 0],
    }
    for row in rows:
        for name, values in expected.items():
            n = values[row["key"][0]]
            # Integer unit conversion only, without using the product's truncate.
            sign = -1 if n < 0 else 1
            assert row[name] == [[sign * (abs(n) // unit) for unit in (10**9, 10**6, 10**3, 1)]]
