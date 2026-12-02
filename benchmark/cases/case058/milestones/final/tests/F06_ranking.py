# feature: F06
"""Ranked results, independent BM25 conformance and stored numeric sorting."""
import math
import pytest
from F06_helpers import ProbeBuilder, RANK_SOURCE


@pytest.fixture(scope="module")
def rank_probe():
    with ProbeBuilder() as builder:
        yield builder.build(RANK_SOURCE)


def test_F06_T01(rank_probe):
    # Frequency/length combinations give nonoverlapping permitted score ranges.
    docs = [" ".join(["cedar"] * n + ["filler"] * (length - n))
            for n, length in [(1, 1000), (1, 200), (1, 40), (12, 12)]]
    payload = {"docs": docs, "term": "cedar"}
    full = rank_probe.run_json(operation="scores", payload=payload)
    assert {r["id"] for r in full} == {0, 1, 2, 3}
    assert [r["score"] for r in full] == sorted((r["score"] for r in full), reverse=True)
    assert [r["id"] for r in full] == [3, 2, 1, 0]
    # FP-06.02 permits approximate scores; each call builds a fresh index.
    # Validate every page against the independent model, not another run's bits.
    counts_lengths = [(1, 1000), (1, 200), (1, 40), (12, 12)]
    average_length = sum(length for _, length in counts_lengths) / len(docs)
    idf = math.log(1 + 0.5 / (len(docs) + 0.5))
    model = {n: idf * 2.2 * count /
             (count + 1.2 * (0.25 + 0.75 * length / average_length))
             for n, (count, length) in enumerate(counts_lengths)}
    # FP-06.02 applies to the full result as well as its pages.
    for row in full:
        assert abs(row["score"] - model[row["id"]]) / model[row["id"]] <= 0.13
    for limit, offset in [(1, 0), (2, 1), (8, 2), (3, 4), (1, 20)]:
        page = rank_probe.run_json(operation="scores", payload=dict(payload, limit=limit, offset=offset))
        assert [r["id"] for r in page] == [r["id"] for r in full[offset:offset + limit]]
        for row in page:
            assert abs(row["score"] - model[row["id"]]) / model[row["id"]] <= 0.13
    assert rank_probe.run_json(operation="zero") == {"panicked": True}


def test_F06_T02(rank_probe):
    # Independent evaluation of the explicitly specified Robertson/Zaragoza
    # variant, not an oracle derived from Velnora's explanations or fieldnorms.
    corpora = [
        ["cedar rare", "cedar " * 3 + "filler " * 8, "cedar " * 7 + "filler " * 30,
         "cedar " + "filler " * 150, "filler " * 9],
        ["cedar rare", "cedar filler", "filler " * 90, "filler " * 3, "rare filler", "cedar filler"],
    ]
    corpora.append([" ".join(["cedar"] * tf + ["rare"] * rare + ["filler"] * pad)
                    for tf, rare, pad in [(41, 0, 400), (73, 1, 1700), (0, 1, 0),
                                          (1, 0, 0), (0, 0, 0), (0, 0, 30)]] + ["filler " * (n+2) for n in range(17)])
    for docs in corpora:
        tokens = [d.split() for d in docs]
        scores = rank_probe.run_json(operation="scores", payload={"docs": docs, "terms": ["cedar", "rare", "filler"]})
        for term in ["cedar", "rare", "filler"]:
            hits = scores[term]
            # FP-06.01 orders the scores actually returned, without a tie rule.
            assert [r["score"] for r in hits] == sorted((r["score"] for r in hits), reverse=True)
            df = sum(term in ts for ts in tokens)
            avg = sum(map(len, tokens)) / len(tokens)
            idf = math.log(1 + (len(tokens) - df + 0.5) / (df + 0.5))
            model = {n: idf * 2.2 * ts.count(term) /
                     (ts.count(term) + 1.2 * (0.25 + 0.75 * len(ts) / avg))
                     for n, ts in enumerate(tokens) if term in ts}
            assert sorted(r["id"] for r in hits) == sorted(model)
            for hit in hits:
                assert hit["score"] > 0
                assert abs(hit["score"] - model[hit["id"]]) / model[hit["id"]] <= 0.13
            positions = {r["id"]: n for n, r in enumerate(hits)}
            for a, av in model.items():
                for b, bv in model.items():
                    if av * 0.87 > bv * 1.13:
                        assert positions[a] < positions[b]
        # Both terms occur once in document zero; only corpus rarity differs.
        cedar, rare = scores["cedar"], scores["rare"]
        if "rare" in tokens[0] and tokens[0].count("cedar") == tokens[0].count("rare"):
            assert next(r["score"] for r in rare if r["id"] == 0) > next(r["score"] for r in cedar if r["id"] == 0)


SORT_DOCS = [
    {"note": "multiple first middle", "u": [20, 1, 90], "i": [-4, -90, 70], "f": [1.25, -8.5, 90.0]},
    {"note": "low", "u": [0], "i": [-12], "f": [-2.5]},
    {"note": "high", "u": [70], "i": [30], "f": [8.125]},
    {"note": "absent", "u": [], "i": [], "f": []},
    {"note": "another multivalue", "u": [40, 100, 2], "i": [9, 80, -100], "f": [4.5, 99.0, -20.0]},
]


def test_F06_T03(rank_probe):
    for field, typ in [("u", "u64"), ("i", "i64"), ("f", "f64")]:
        for asc in [True, False]:
            expected = sorted([0, 1, 2, 4], key=lambda n: SORT_DOCS[n][field][0], reverse=not asc) + [3]
            for limit, offset in [(20, 0), (2, 1), (3, 3), (1, 9)]:
                out = rank_probe.run_json(operation="numeric", payload={"docs": SORT_DOCS, "field": field,
                    "type": typ, "asc": asc, "limit": limit, "offset": offset})
                rows = out["ok"]
                assert [r["id"] for r in rows] == expected[offset:offset + limit]
                for row in rows:
                    source = SORT_DOCS[row["id"]]
                    assert row["sort"] == (source[field][0] if source[field] else None)
                    assert row["note"] == source["note"]
                    assert sorted(row["stored"]) == sorted(source[field])


def test_F06_T04(rank_probe):
    base = {"docs": SORT_DOCS, "type": "u64", "asc": True}
    valid = rank_probe.run_json(operation="numeric", payload=dict(base, field="u"))
    assert [r["id"] for r in valid["ok"]] == [1, 0, 4, 2, 3]
    for field, typ in [("unknown", "u64"), ("plain", "u64"), ("u", "i64"), ("i", "f64"), ("f", "u64")]:
        assert rank_probe.run_json(operation="numeric", payload=dict(base, field=field, type=typ)) == {"error": "FieldNotFound" if field == "unknown" else "SchemaError"}


def test_F06_T05(rank_probe):
    docs = ["cedar cedar birch", "cedar filler", "birch birch filler", "filler"]
    for occur, second, ids in [("should", "should", {0, 1, 2}),
                               ("must", "should", {0, 1}),
                               ("must", "must", {0})]:
        for clause_boost, boost in [(1.0, 1.0), (2.5, 1.0), (0.0, 1.0), (2.5, 3.0), (1.0, 0.0)]:
            clauses = [{"occur": occur, "term": "cedar", "boost": clause_boost},
                       {"occur": second, "term": "birch", "boost": 1.0}]
            out = rank_probe.run_json(operation="scores", payload={"docs": docs, "kind": "boolean", "clauses": clauses, "boost": boost, "with_terms": ["cedar", "birch"]})
            singles = {term: {r["id"]: r["score"] for r in hits} for term, hits in out["terms"].items()}
            for term, members in [("cedar", {0, 1}), ("birch", {0, 2})]:
                assert set(singles[term]) == members
                assert all(v > 0 for v in singles[term].values())
            hits = out["hits"]
            assert [r["score"] for r in hits] == sorted((r["score"] for r in hits), reverse=True)
            assert {r["id"] for r in hits} == ids
            for row in hits:
                expected = boost * (clause_boost * singles["cedar"].get(row["id"], 0) + singles["birch"].get(row["id"], 0))
                if expected == 0:
                    assert row["score"] == 0
                else:
                    assert row["score"] == pytest.approx(expected, rel=2e-6)
