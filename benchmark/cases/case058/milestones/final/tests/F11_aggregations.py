# feature: F11
"""Acceptance checks of aggregation values, memberships, selection and limits."""
import pytest
from F11_helpers import (ProbeBuilder, AGGREGATION_SOURCE, aggregate, agg_result,
                         metric_request, assert_metrics, bucket_pairs, bucket_request, aggregation_key, mean_value)


@pytest.fixture(scope="module")
def aggregation_probe():
    with ProbeBuilder() as builder:
        yield builder.build(AGGREGATION_SOURCE)


def test_F11_T01(aggregation_probe):
    rows = [{"i": [-7, 2, 2], "u": [1, 4, 4], "f": [-1.5, 2.25, 2.25],
             "nanos": [1000000000, 2000000000, 2000000000]},
            {"i": [9], "u": [11], "f": [6.5], "nanos": [5000000000]},
            {"i": [100], "u": [100], "f": [100], "nanos": [100000000000]}]
    fields = ["i", "u", "f", "date"]
    results = aggregate(aggregation_probe, rows, [metric_request(f) for f in fields], query="id:[0 TO 1]")
    for result, vals in zip(results, [[-7, 2, 2, 9], [1, 4, 4, 11],
                                      [-1.5, 2.25, 2.25, 6.5], [1e9, 2e9, 2e9, 5e9]]):
        assert_metrics(agg_result(result), vals)


def test_F11_T02(aggregation_probe):
    rows = [{"i": [3, 3]}, {}, {"i": []}, {"i": [-2]}]
    results = aggregate(aggregation_probe, rows, [metric_request("i"), metric_request("i", 7)])
    assert_metrics(agg_result(results[0]), [3, 3, -2])
    assert_metrics(agg_result(results[1]), [3, 3, -2, 7, 7])
    for docs in [[], [{}]]:
        assert_metrics(agg_result(aggregate(aggregation_probe, docs, [metric_request("i")])[0]), [])


def test_F11_T03(aggregation_probe):
    rows = [{"i": 4, "text": "live", "flag": True, "ip": "10.0.0.1", "slow": "x",
             "j": {"number": 8, "word": "str", "mixed": [7, "word"]}}]
    for field in ["i", "text", "flag", "ip"]:
        r = agg_result(aggregate(aggregation_probe, rows, [{"n": {"value_count": {"field": field}}}])[0])
        assert r["n"]["value"] == 1
    for path, expected in [("j.number", [8]), ("j.mixed", [7])]:
        req = metric_request(path)
        req.pop("value_count")
        result = agg_result(aggregate(aggregation_probe, rows, [req])[0])
        # Numeric statistics exclude the text column at the same JSON path.
        statistics = {"count": 1, "sum": expected[0], "min": expected[0], "max": expected[0], "avg": expected[0]}
        assert {name: result["stats"][name] for name in statistics if name != "avg"} == {
            name: value for name, value in statistics.items() if name != "avg"}
        assert result["stats"]["avg"] == mean_value(expected[0], expected)
        assert all(result[op]["value"] == expected[0] for op in ["sum", "min", "max"])
        assert result["avg"]["value"] == mean_value(expected[0], expected)
    for field in ["unknown", "j.absent", "text", "flag", "ip", "j.word"]:
        req = metric_request(field)
        # Value count accepts these types; the numerical metrics do not.
        if field not in ["unknown", "j.absent"]:
            req.pop("value_count")
        result = agg_result(aggregate(aggregation_probe, rows, [req])[0])
        if field in ["unknown", "j.absent"]:
            assert result["value_count"]["value"] == 0
        statistics = {"count": 0, "sum": 0, "min": None, "max": None, "avg": None}
        assert {name: result["stats"][name] for name in statistics} == statistics
        assert result["sum"]["value"] == 0
        assert all(result[op]["value"] is None for op in ["min", "max", "avg"])
    for field, value in [("i", -4), ("u", 4), ("f", 4.5), ("date", None)]:
        docs = [{field: value}] if field != "date" else [{"nanos": 4000000000}]
        reqs = [bucket_request("histogram", field, interval=10),
                bucket_request("range", field, ranges=[{"to": 10}, {"from": 10}])]
        histogram, ranges = [agg_result(r)["group"] for r in aggregate(aggregation_probe, docs, reqs)]
        assert bucket_pairs(histogram) == [((-10 if field == "i" else 4000 if field == "date" else 0), 1)]
        assert [b["doc_count"] for b in ranges["buckets"]] == ([0, 1] if field == "date" else [1, 0])
    refused = aggregate(aggregation_probe, rows, [{"n": {"sum": {"field": "slow"}}}])[0]
    assert refused["error"] in {"InvalidArgument", "SchemaError", "InvalidRequest"}
    for kind, field, options in [("histogram", "text", {"interval": 2}),
                                  ("range", "flag", {"ranges": [{"to": 2}, {"from": 2}]}),
                                  ("date_histogram", "i", {"fixed_interval": "1s"})]:
        group = agg_result(aggregate(aggregation_probe, rows, [bucket_request(kind, field, **options)])[0])["group"]
        if kind == "range":
            assert [b["doc_count"] for b in group["buckets"]] == [0, 0]
        else:
            assert bucket_pairs(group) == []


def test_F11_T04(aggregation_probe):
    rows = [{"i": [-2, 0, 0, 6], "f": [2, 8]}, {"i": [3, 6], "f": [5]},
            {"i": [10], "f": [11]}, {"i": [1], "f": [7]}]
    request = bucket_request("range", "i", {"s": {"sum": {"field": "f"}}},
                             ranges=[{"from": 5, "to": 9}, {"from": 0, "to": 2}])
    bs = agg_result(aggregate(aggregation_probe, rows, [request])[0])["group"]["buckets"]
    # AggregationResults: unbounded endpoints are omitted, not null.
    assert [("from" in b, "to" in b) for b in bs] == [(False, True), (True, True), (True, True), (True, True), (True, False)]
    assert [(b.get("from"), b.get("to"), b["doc_count"], b["s"]["value"]) for b in bs] == [
        (None, 0, 1, 10), (0, 2, 2, 17), (2, 5, 1, 5), (5, 9, 2, 15), (9, None, 1, 11)]
    dates = [{"nanos": [1000000000, 2000000000]}, {"nanos": 3000000000}, {"nanos": 5000000000}]
    req = bucket_request("range", "date", ranges=[{"to": 2000000000}, {"from": 2000000000, "to": 4000000000}, {"from": 4000000000}])
    assert [b["doc_count"] for b in agg_result(aggregate(aggregation_probe, dates, [req])[0])["group"]["buckets"]] == [1, 2, 1]
    empty = bucket_request("range", "i", ranges=[{"to": 0}, {"from": 0, "to": 2}, {"from": 2}])
    assert [b["doc_count"] for b in agg_result(aggregate(aggregation_probe, [{"i": -1}, {"i": 2}], [empty])[0])["group"]["buckets"]] == [1, 0, 1]


def test_F11_T05(aggregation_probe):
    rows = [{"i": [-6, -5, -5, 5], "f": [2, 8]}, {"i": [0, 1], "f": [4]}, {"i": 16, "f": 7}]
    child = {"s": {"sum": {"field": "f"}}}
    reqs = [bucket_request("histogram", "i", child, interval=5, **opts) for opts in [{}, {"offset": 2}, {"min_doc_count": 2}]]
    rs = [agg_result(r)["group"] for r in aggregate(aggregation_probe, rows, reqs)]
    assert bucket_pairs(rs[0]) == [(-10, 1), (-5, 1), (0, 1), (5, 1), (10, 0), (15, 1)]
    assert [b["s"]["value"] for b in rs[0]["buckets"]] == [10, 10, 4, 10, 0, 7]
    assert bucket_pairs(rs[1]) == [(-8, 1), (-3, 1), (2, 1), (7, 0), (12, 1)]
    assert bucket_pairs(rs[2]) == []
    req = bucket_request("histogram", "date", interval=2000, offset=500)
    assert bucket_pairs(agg_result(aggregate(aggregation_probe, [{"nanos": [500000000, 2499000000, 2500000000]}], [req])[0])["group"]) == [(500, 1), (2500, 1)]

    # FP-11.06 permits fractional numeric intervals and offsets.
    fractional = bucket_request("histogram", "f", interval=0.5, offset=0.25)
    assert bucket_pairs(agg_result(aggregate(aggregation_probe,
        [{"f": [-0.375, -0.25, 0.125]}, {"f": 0.25}], [fractional])[0])["group"]) == [(-0.75, 1), (-0.25, 1), (0.25, 1)]


def test_F11_T06(aggregation_probe):
    req = bucket_request("histogram", "i", interval=5, offset=2, extended_bounds={"min": -4, "max": 8})
    rs = [agg_result(aggregate(aggregation_probe, docs, [req])[0])["group"] for docs in [[], [{"i": [-10, 20]}]]]
    assert bucket_pairs(rs[0]) == [(-8, 0), (-3, 0), (2, 0), (7, 0)]
    assert bucket_pairs(rs[1]) == [(-13, 1), (-8, 0), (-3, 0), (2, 0), (7, 0), (12, 0), (17, 1)]


def test_F11_T07(aggregation_probe):
    # Independently specified fixed UTC durations, not calendar arithmetic.
    for unit, ms in [("ms", 1), ("s", 1000), ("m", 60000), ("h", 3600000), ("d", 86400000)]:
        rows = [{"nanos": [0, ms*1000000, ms*1000000, 3*ms*1000000], "i": [2, 5]},
                {"nanos": 7*ms*1000000, "i": [11]}]
        req = bucket_request("date_histogram", "date", {"s": {"sum": {"field": "i"}}}, fixed_interval="2"+unit, offset="1"+unit)
        group = agg_result(aggregate(aggregation_probe, rows, [req])[0])["group"]
        assert bucket_pairs(group) == [(-ms, 1), (ms, 1), (3*ms, 1), (5*ms, 0), (7*ms, 1)]
        assert [b["s"]["value"] for b in group["buckets"]] == [7, 7, 7, 0, 11]
    req = bucket_request("date_histogram", "date", fixed_interval="2s", extended_bounds={"min": 1000, "max": 5000})
    assert bucket_pairs(agg_result(aggregate(aggregation_probe, [], [req])[0])["group"]) == [(0, 0), (2000, 0), (4000, 0)]
    assert bucket_pairs(agg_result(aggregate(aggregation_probe, [{"nanos": [-1000000000, 7000000000]}], [req])[0])["group"]) == [(-2000, 1), (0, 0), (2000, 0), (4000, 0), (6000, 1)]
    no_bounds = bucket_request("date_histogram", "date", fixed_interval="2s")
    assert bucket_pairs(agg_result(aggregate(aggregation_probe, [], [no_bounds])[0])["group"]) == []
    req = bucket_request("date_histogram", "date", fixed_interval="2s", min_doc_count=2)
    assert bucket_pairs(agg_result(aggregate(aggregation_probe, [{"nanos": 0}, {"nanos": 1000000000}, {"nanos": 4000000000}], [req])[0])["group"]) == [(0, 2)]


def test_F11_T08(aggregation_probe):
    for field, vals, keys, missing in [("i", [-3, 7], [-3, 7], 9), ("u", [2, 11], [2, 11], 9),
          ("f", [-1.5, 2.5], [-1.5, 2.5], 9), ("text", ["a", "z"], ["a", "z"], "missing"),
          ("flag", [False, True], [0, 1], "missing"),
          ("ip", ["10.0.0.2", "10.0.0.10"], ["::ffff:10.0.0.2", "::ffff:10.0.0.10"], "10.0.0.9")]:
        rows = [{field: [vals[0], vals[0], vals[1]], "i" if field != "i" else "u": [3, 5]},
                {field: vals[1], "i" if field != "i" else "u": [11]}, {"i" if field != "i" else "u": [13]}]
        child = {"s": {"sum": {"field": "i" if field != "i" else "u"}}}
        order = {"_count": "desc"} if field == "ip" else {"_key": "asc"}
        reqs = [bucket_request("terms", field, child, size=20, order=order, **opts) for opts in [{}, {"missing": missing}]]
        r, m = [agg_result(r)["group"] for r in aggregate(aggregation_probe, rows, reqs)]
        pairs = [(aggregation_key(field, k), c) for k, c in bucket_pairs(r)]
        expected_pairs = [(aggregation_key(field, keys[0]), 1), (aggregation_key(field, keys[1]), 2)]
        # IP terms are checked by address identity; key ordering applies to the other types.
        if field == "ip":
            assert pairs == list(reversed(expected_pairs))
        else:
            assert pairs == expected_pairs
        assert {aggregation_key(field, b["key"]): b["s"]["value"] for b in r["buckets"]} == {
            aggregation_key(field, keys[0]): 8, aggregation_key(field, keys[1]): 19}
        if field == "ip":
            counts = [b["doc_count"] for b in m["buckets"]]
            assert counts == sorted(counts, reverse=True)
        assert sum(b["doc_count"] for b in m["buckets"]) == 4
        replacement = missing if field != "ip" else "::ffff:10.0.0.9"
        expected = {keys[0]: 1, keys[1]: 2}
        expected[replacement] = expected.get(replacement, 0) + 1
        assert len(m["buckets"]) == len(expected)
        assert {aggregation_key(field, k): c for k, c in bucket_pairs(m)} == {aggregation_key(field, k): c for k, c in expected.items()}
        expected_sums = {aggregation_key(field, keys[0]): 8, aggregation_key(field, keys[1]): 19,
                         aggregation_key(field, replacement): 13}
        assert {aggregation_key(field, b["key"]): b["s"]["value"] for b in m["buckets"]} == expected_sums


def test_F11_T09(aggregation_probe):
    # A default limit covering the whole vocabulary must yield exact live buckets.
    # The larger truncated example below deliberately allows approximate results.
    complete = [{"text": f"complete{n}"} for n in range(10) for _ in range(n+1)]
    default_complete = agg_result(aggregate(aggregation_probe, complete,
        [bucket_request("terms", "text")])[0])["group"]
    assert bucket_pairs(default_complete) == [(f"complete{n}", n+1) for n in range(9, -1, -1)]
    rows = [{"text": f"t{n:02}", "i": 100-n} for n in range(13) for _ in range(n+1)]
    child = {"m": {"avg": {"field": "i"}}}
    default = agg_result(aggregate(aggregation_probe, rows, [bucket_request("terms", "text")])[0])["group"]
    assert len(default["buckets"]) == 10
    assert len({b["key"] for b in default["buckets"]}) == len(default["buckets"])
    truth = {f"t{n:02}": n+1 for n in range(13)}
    assert all(b["key"] in truth and 0 < b["doc_count"] <= truth[b["key"]] for b in default["buckets"])
    # FP-11.08: a reported upper bound must cover the actual omitted count.
    bound = default["doc_count_error_upper_bound"]
    assert bound >= 0
    assert all(truth[b["key"]] - b["doc_count"] <= bound for b in default["buckets"])
    if default["doc_count_error_upper_bound"] == 0:
        assert bucket_pairs(default) == [(f"t{n:02}", n+1) for n in range(12, -1, -1)][:len(default["buckets"])]
    assert [b["doc_count"] for b in default["buckets"]] == sorted([b["doc_count"] for b in default["buckets"]], reverse=True)
    for target in ["_key", "_count", "m"]:
        for direction in ["asc", "desc"]:
            req = bucket_request("terms", "text", child, size=20, order={target: direction}, min_doc_count=3)
            bs = agg_result(aggregate(aggregation_probe, rows, [req])[0])["group"]["buckets"]
            expected = sorted(range(2, 13), key=lambda n: (f"t{n:02}" if target == "_key" else n+1 if target == "_count" else 100-n), reverse=direction == "desc")
            assert [(b["key"], b["doc_count"], b["m"]["value"]) for b in bs] == [(f"t{n:02}", n+1, mean_value(100-n, [100-n])) for n in expected]
    req = bucket_request("terms", "text", size=3, order={"_count": "desc"}, show_term_doc_count_error=True)
    group = agg_result(aggregate(aggregation_probe, rows, [req])[0])["group"]
    assert len(group["buckets"]) == 3
    assert len({b["key"] for b in group["buckets"]}) == 3
    bound = group["doc_count_error_upper_bound"]
    assert bound >= 0
    for b in group["buckets"]:
        assert b["key"] in truth
        assert 0 < b["doc_count"] <= truth[b["key"]]
        assert truth[b["key"]] - b["doc_count"] <= bound
    counts = [b["doc_count"] for b in group["buckets"]]
    assert counts == sorted(counts, reverse=True)
    if group["doc_count_error_upper_bound"] == 0:
        assert bucket_pairs(group) == [("t12", 13), ("t11", 12), ("t10", 11)]


def test_F11_T10(aggregation_probe):
    rows = [{"text": "b", "i": 2, "flag": True, "ip": "10.0.0.2"},
            {"text": "a", "i": 1, "flag": False, "ip": "10.0.0.1"}, {"text": "c", "i": 3}]
    reqs = [bucket_request("terms", "text", size=10, min_doc_count=m, order={"_key": "asc"}) for m in [0, 1]]
    r = aggregate(aggregation_probe, rows, reqs, query="id:0")
    assert bucket_pairs(agg_result(r[0])["group"]) == [("a", 0), ("b", 1), ("c", 0)]
    assert bucket_pairs(agg_result(r[1])["group"]) == [("b", 1)]
    limited_keys = bucket_request("terms", "text", size=2, min_doc_count=0, order={"_key": "desc"})
    pairs = bucket_pairs(agg_result(aggregate(aggregation_probe, rows, [limited_keys], query="id:0")[0])["group"])
    assert len(pairs) == len(dict(pairs)) == 2
    assert [key for key, _ in pairs] == sorted((key for key, _ in pairs), reverse=True)
    for key, count in pairs:
        assert key in {"a", "b", "c"}
        assert 0 <= count <= (1 if key == "b" else 0)
    if dict(pairs).get("b") == 1:
        assert pairs == [("c", 0), ("b", 1)]
    limited = bucket_request("terms", "text", size=2, min_doc_count=0,
                             order={"_count": "desc"}, show_term_doc_count_error=True)
    group = agg_result(aggregate(aggregation_probe, rows, [limited], query="id:0")[0])["group"]
    pairs = bucket_pairs(group)
    assert len(pairs) == len(dict(pairs)) == 2
    bound = group["doc_count_error_upper_bound"]
    assert bound >= 0
    truth = {"a": 0, "b": 1, "c": 0}
    for key, count in pairs:
        assert key in truth
        assert 0 <= count <= truth[key]
        assert truth[key] - count <= bound
    assert [count for _, count in pairs] == sorted((count for _, count in pairs), reverse=True)
    if bound == 0:
        assert pairs[0] == ("b", 1)
        assert pairs[1][0] in {"a", "c"} and pairs[1][1] == 0
    for field, key in [("i", 2), ("flag", 1), ("ip", "::ffff:10.0.0.2")]:
        req = bucket_request("terms", field, size=10, min_doc_count=0)
        pairs = bucket_pairs(agg_result(aggregate(aggregation_probe, rows, [req], query="id:0")[0])["group"])
        assert [(aggregation_key(field, k), c) for k, c in pairs] == [(aggregation_key(field, key), 1)]
    req = bucket_request("terms", "text", size=10)
    assert bucket_pairs(agg_result(aggregate(aggregation_probe, rows, [req], query="id:99")[0])["group"]) == []


def test_F11_T11(aggregation_probe):
    # Two independent commits give competing local leaders. Exact implementations
    # remain valid; no particular omission or error-bound tightness is required.
    weights = {"left": 2, "shared": 5, "local_a": 3, "local_b": 7}
    first = [("left", 22), ("shared", 3), ("local_a", 15)]
    second = [("left", 3), ("shared", 20), ("local_b", 17)]
    rows = [{"text": key, "i": weights[key]} for key, count in first+second for _ in range(count)]
    truth = {key: sum(count for k, count in first+second if k == key) for key in weights}
    req = bucket_request("terms", "text", {"s": {"sum": {"field": "i"}}}, size=2,
                         segment_size=2, show_term_doc_count_error=True)
    group = agg_result(aggregate(aggregation_probe, rows, [req], commit_every=40)[0])["group"]
    assert len(group["buckets"]) == 2
    assert len({b["key"] for b in group["buckets"]}) == len(group["buckets"])
    bound = group["doc_count_error_upper_bound"]
    assert bound >= 0
    for b in group["buckets"]:
        key = b["key"]
        assert key in truth
        assert 0 < b["doc_count"] <= truth[key]
        assert truth[key] - b["doc_count"] <= bound
        assert b["s"]["value"] in {weights[key]*n for n in range(truth[key]+1)}
    # FP-11.08 fixes descending count order even when counts are approximate.
    counts = [b["doc_count"] for b in group["buckets"]]
    assert counts == sorted(counts, reverse=True)
    if bound == 0:
        assert bucket_pairs(group) == [("left", 25), ("shared", 23)]


def test_F11_T12(aggregation_probe):
    rows = [{"text": ["a", "b"], "i": [1, 6], "nanos": 0},
            {"text": "a", "i": [2], "nanos": 2000000000},
            {"text": "b", "i": [3], "nanos": 4000000000},
            {"text": "a", "i": [90], "nanos": 0}]
    leaf = {"s": {"sum": {"field": "i"}}}
    children = {}
    for name, kind, field, opts in [("r", "range", "i", {"ranges": [{"to": 5}, {"from": 5}]}),
        ("h", "histogram", "i", {"interval": 5}), ("d", "date_histogram", "date", {"fixed_interval": "2s"}),
        ("t", "terms", "text", {"size": 10, "order": {"_key": "asc"}})]:
        children[name] = bucket_request(kind, field, leaf, **opts)["group"]
    req = {"a": {"filter": "text:a", "aggs": children}, "b": {"filter": "text:b", "aggs": leaf}}
    result = agg_result(aggregate(aggregation_probe, rows, [req], query="id:[0 TO 2]")[0])
    assert result["a"]["doc_count"] == result["b"]["doc_count"] == 2
    assert result["b"]["s"]["value"] == 10
    expected = {"r": [(2, 9), (1, 7)], "h": [(2, 9), (1, 7)],
                "d": [(1, 7), (1, 2)], "t": [(2, 9), (1, 7)]}
    for name, pairs in expected.items():
        assert [(b["doc_count"], b["s"]["value"]) for b in result["a"][name]["buckets"]] == pairs


def test_F11_T13(aggregation_probe):
    valid = [bucket_request("histogram", "i", interval=2),
             bucket_request("date_histogram", "date", fixed_interval="1s"),
             bucket_request("range", "i", ranges=[{"to": 2}, {"from": 2}]),
             bucket_request("terms", "text", {"m": {"max": {"field": "i"}}}, order={"m": "asc"})]
    invalid = [bucket_request("histogram", "i", interval=n) for n in [0, -2]]
    invalid += [bucket_request("range", "i", ranges=[{"from": 0, "to": 5}, {"from": 3, "to": 8}]),
                bucket_request("terms", "text", order={"absent": "asc"}),
                bucket_request("histogram", "i", interval=2, extended_bounds={"min": 0, "max": 4}, min_doc_count=1)]
    invalid += [bucket_request("date_histogram", "date", **opts) for opts in [
        {"calendar_interval": "1M"}, {"fixed_interval": "1.5s"}, {"fixed_interval": "0s"},
        {"fixed_interval": "-1s"}, {"fixed_interval": "1s", "min_doc_count": 1, "extended_bounds": {"min": 0, "max": 4000}}]]
    rows = [{"i": 1, "nanos": 1000000000, "text": "live"}]
    for r in aggregate(aggregation_probe, rows, valid):
        assert "result" in r, r
    for r in aggregate(aggregation_probe, rows, invalid):
        assert r.get("error") in {"RequestParse", "InvalidArgument", "InvalidRequest", "DateHistogramParseError"}, r


def test_F11_T14(aggregation_probe):
    rows = [{"i": [0, 2], "text": ["a", "b"], "nanos": [0, 2000000000]}]
    families = [bucket_request("range", "i", ranges=[{"to": 1}, {"from": 1}]),
                bucket_request("histogram", "i", interval=1),
                bucket_request("date_histogram", "date", fixed_interval="1s"),
                bucket_request("terms", "text", size=10)]
    for req, count in zip(families, [2, 3, 3, 2]):
        result = agg_result(aggregate(aggregation_probe, rows, [req], limit=count)[0])
        assert len(result["group"]["buckets"]) == count
        assert aggregate(aggregation_probe, rows, [req], limit=count-1)[0]["error"] == "BucketLimitExceeded"
    combined = {f"family{n}": req["group"] for n, req in enumerate(families)}
    result = agg_result(aggregate(aggregation_probe, rows, [combined], limit=10)[0])
    assert [len(result[f"family{n}"]["buckets"]) for n in range(4)] == [2, 3, 3, 2]
    assert aggregate(aggregation_probe, rows, [combined], limit=9)[0]["error"] == "BucketLimitExceeded"
    nested = bucket_request("terms", "text", families[1], size=10)
    wrapped = {"f": {"filter": "*", "aggs": nested}}
    result = agg_result(aggregate(aggregation_probe, rows, [wrapped], limit=8)[0])
    assert len(result["f"]["group"]["buckets"]) == 2
    assert all(len(b["group"]["buckets"]) == 3 for b in result["f"]["group"]["buckets"])
    assert aggregate(aggregation_probe, rows, [wrapped], limit=7)[0]["error"] == "BucketLimitExceeded"
    selected = bucket_request("histogram", "i", interval=1, min_doc_count=1)
    assert bucket_pairs(agg_result(aggregate(aggregation_probe, rows, [selected], limit=2)[0])["group"]) == [(0, 1), (2, 1)]
    selected = bucket_request("terms", "text", size=1, order={"_key": "asc"}, show_term_doc_count_error=True)
    group = agg_result(aggregate(aggregation_probe, rows, [selected], limit=1)[0])["group"]
    pairs = bucket_pairs(group)
    assert len(pairs) == 1
    assert pairs[0][0] in {"a", "b"} and pairs[0][1] == 1
    if group["doc_count_error_upper_bound"] == 0:
        assert pairs == [("a", 1)]


def test_F11_T15(aggregation_probe):
    for count in [65000, 65001]:
        req = bucket_request("histogram", "i", interval=1, extended_bounds={"min": 0, "max": count-1})
        result = aggregate(aggregation_probe, [], [req])[0]
        if count == 65000:
            assert bucket_pairs(agg_result(result)["group"]) == [(n, 0) for n in range(count)]
        else:
            assert result["error"] == "BucketLimitExceeded"
