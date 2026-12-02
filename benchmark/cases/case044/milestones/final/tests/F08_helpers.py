# feature: F08
"""Readers for public numeric replies and an independent spherical oracle."""
import math


def scored(reply):
    assert isinstance(reply, list) and len(reply) % 2 == 0, reply
    pairs = [(reply[i], float(reply[i + 1])) for i in range(0, len(reply), 2)]
    assert all(isinstance(member, bytes) for member, _ in pairs), reply
    assert len({member for member, _ in pairs}) == len(pairs), reply
    return pairs


def sphere_distance(a, b):
    lon1, lat1, lon2, lat2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371000 * 2 * math.asin(math.sqrt(h))


def geo_close(actual, expected):
    assert abs(float(actual) - expected) <= 0.005 * expected + 1, (actual, expected)


def coordinates(actual, expected):
    assert isinstance(actual, list) and len(actual) == 2, actual
    for value, target in zip(actual, expected):
        assert abs(float(value) - target) <= 0.00001, (actual, expected)
