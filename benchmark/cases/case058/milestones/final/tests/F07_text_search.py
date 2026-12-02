# feature: F07
"""Acceptance of exact positional, approximate and whole-term regex search."""
import pytest
from F07_helpers import ProbeBuilder, TEXT_SEARCH_SOURCE


@pytest.fixture(scope="module")
def text_search_probe():
    with ProbeBuilder() as builder:
        yield builder.build(TEXT_SEARCH_SOURCE)


def test_F07_T01(text_search_probe):
    docs = ["amber blue cedar dune", "pad pad amber blue cedar dune",
            "amber gap blue cedar dune", "amber blue gap cedar dune",
            "dune cedar blue amber", "amber blue cedar", "amber blue blue cedar dune",
            "amber gap gap cedar dune", "amber blue cedar dune amber blue cedar dune"]
    specs = [
        {"terms": [[0, "amber"], [1, "blue"], [2, "cedar"], [3, "dune"]]},
        {"terms": [[7, "amber"], [8, "blue"], [9, "cedar"], [10, "dune"]]},
        {"terms": [[0, "amber"], [2, "blue"], [3, "cedar"], [4, "dune"]]},
        {"terms": [[0, "amber"], [1, "blue"], [3, "cedar"], [4, "dune"]]},
        {"terms": [[0, "amber"], [3, "cedar"]]},
        {"terms": [[0, "blue"], [1, "blue"]]},
        {"terms": [[0, "amber"], [1, "missing"]]},
        {"terms": [[0, "amber"], [1, "blue"]], "no_positions": True}]
    got = text_search_probe.run_json(operation="search", payload={"mode": "phrase", "docs": docs, "queries": specs})
    assert got == [{"ids": ids} for ids in [[0, 1, 8], [0, 1, 8], [2, 6], [3, 6], [2, 3, 6, 7], [6], []]] + [{"error": "SchemaError"}]


def test_F07_T02(text_search_probe):
    # Each candidate isolates a whole-character edit or the allowance boundary.
    docs = ["planet", "planets", "plane", "planex", "plnaet", "planxyz", "planetary", "xplanetx", "comet",
            "café", "cafe", "caf", "cafés", "caffè"]
    specs = [{"text": "planet", "distance": d, "transpose": t}
             for d, t in [(0, False), (1, False), (1, True), (2, False), (2, True)]]
    specs += [{"text": "café", "distance": 1, "transpose": False},
              {"text": "planet", "distance": 3, "transpose": False},
              {"numeric": True, "distance": 1, "transpose": True}]
    got = text_search_probe.run_json(operation="search", payload={"mode": "fuzzy", "docs": docs, "queries": specs})
    assert got == [{"ids": ids} for ids in [[0], [0, 1, 2, 3], [0, 1, 2, 3, 4],
                  [0, 1, 2, 3, 4, 7], [0, 1, 2, 3, 4, 7], [9, 10, 11, 12]]] + [{"error": "InvalidArgument"}] * 2


def test_F07_T03(text_search_probe):
    docs = ["a", "ab", "abb", "abbb", "ac", "ax", "a.", "a*", "A", "xab", "abx", "a\n", "", "b", "c", "abc", "café"]
    # Explicit finite-language oracles, not the product's regex implementation.
    vectors = [
        ("ab", [1]), ("A", [8]), (r"a\.", [6]), (r"a\*", [7]),
        ("a(b|c)", [1, 4]), ("a[bc]", [1, 4]), ("[a-c]", [0, 13, 14]), ("a[^bc]", [5, 6, 7, 11]),
        ("a.", [1, 4, 5, 6, 7]), ("ab?", [0, 1]), ("ab*", [0, 1, 2, 3]),
        ("ab+", [1, 2, 3]), ("ab{2}", [2]), ("ab{1,2}", [1, 2]),
        ("ab{0}", [0]), ("(ab|c)+", [1, 14, 15]), ("café", [16])]
    malformed = ["[ab", "(ab", "*ab", "a{3,2}", "a\\"]
    specs = [{"pattern": p} for p, _ in vectors] + [{"pattern": p} for p in malformed]
    got = text_search_probe.run_json(operation="search", payload={"mode": "regex", "docs": docs, "queries": specs})
    assert got == [{"ids": ids} for _, ids in vectors] + [{"error": "InvalidArgument"}] * len(malformed)


def test_F07_T04(text_search_probe):
    # One occurrence per term: the signed separation is independently known.
    separations = list(range(-4, 0)) + list(range(1, 7))
    docs = [("amber " + "gap " * (s - 1) + "blue") if s > 0 else
            ("blue " + "gap " * (-s - 1) + "amber") for s in separations]
    docs += ["amber only", "blue only", "other", "amber gap blue amber blue"]
    cases = [(1, a) for a in range(5)] + [(3, a) for a in range(4)]
    specs = [{"terms": [[5, "amber"], [5 + distance, "blue"]], "slop": allowance}
             for distance, allowance in cases]
    got = text_search_probe.run_json(operation="search", payload={"mode": "phrase", "docs": docs, "queries": specs})
    expected = []
    for distance, allowance in cases:
        ids = [i for i, actual in enumerate(separations) if abs(actual - distance) <= allowance]
        if any(abs(actual - distance) <= allowance for actual in [2, 4, -1, 1]):
            ids.append(13)
        expected.append({"ids": ids})
    assert got == expected
