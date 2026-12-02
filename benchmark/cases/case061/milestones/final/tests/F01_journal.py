# feature: F01
"""Acceptance of journal transactions through real reports and exports."""

from collections import Counter
from decimal import Decimal
from uuid import UUID

from F01_helpers import (exported_quantities, journal_ok, journal_rejected,
                         journal_txn, point_coordinates, register_quantities, timestamp_instant)


def test_balancing_and_original_priced_quantities(tmp_path):
    journal = (
        journal_txn(" Assets:Wallet  12.75 EUR\n Equity:Opening  -12.75 EUR\n")
        + journal_txn(" Expenses:Food  2.5 EUR\n Expenses:Travel  4.25 EUR\n Assets:Cash\n", header="2024-02-13")
        + journal_txn(" Assets:Shares  3 ACME @ 7.25 EUR ; purchase\n Assets:Cash\n", header="2024-02-14")
        + journal_txn(" Assets:Shares  -2 ACME = -13.5 EUR\n Assets:Cash\n", header="2024-02-15")
        + journal_txn(" Assets:Shares  4 ACME = 29 EUR\n Assets:Cash\n", header="2024-02-16")
        + journal_txn(" Assets:Shares  -1 ACME @ 8 EUR\n Assets:Cash  8 EUR\n", header="2024-02-17"))
    register, _, identity = journal_ok(tmp_path, journal)
    expected = [
        ("Assets:Wallet", "12.75", "EUR", "12.75", "EUR"),
        ("Equity:Opening", "-12.75", "EUR", "-12.75", "EUR"),
        ("Expenses:Food", "2.5", "EUR", "2.5", "EUR"),
        ("Expenses:Travel", "4.25", "EUR", "4.25", "EUR"),
        ("Assets:Cash", "-6.75", "EUR", "-6.75", "EUR"),
        ("Assets:Shares", "3", "ACME", "21.75", "EUR"),
        ("Assets:Cash", "-21.75", "EUR", "-21.75", "EUR"),
        ("Assets:Shares", "-2", "ACME", "-13.5", "EUR"),
        ("Assets:Cash", "13.5", "EUR", "13.5", "EUR"),
        ("Assets:Shares", "4", "ACME", "29", "EUR"),
        ("Assets:Cash", "-29", "EUR", "-29", "EUR"),
        ("Assets:Shares", "-1", "ACME", "-8", "EUR"),
        ("Assets:Cash", "8", "EUR", "8", "EUR")]
    assert len(register["transactions"]) == 6
    expected_groups = [expected[:2], expected[2:5], expected[5:7], expected[7:9], expected[9:11], expected[11:]]
    observed_groups = {timestamp_instant(t["txn"]["timestamp"]): register_quantities({"transactions": [t]})
                       for t in register["transactions"]}
    assert observed_groups == {
        timestamp_instant(f"2024-02-{day}T00:00:00Z"): Counter((a, Decimal(q), c) for a, q, c, _, _ in group)
        for day, group in zip(range(12, 18), expected_groups, strict=True)}
    assert register_quantities(register) == Counter((a, Decimal(q), c) for a, q, c, _, _ in expected)
    assert exported_quantities(identity) == Counter((a, Decimal(q), c, Decimal(v), vc) for a, q, c, v, vc in expected)
    comments = [p["comment"] for t in register["transactions"] for p in t["postings"] if "comment" in p]
    assert comments == ["purchase"]


def test_reject_invalid_balances_amounts_and_prices(tmp_path):
    # FP-01.02 infers a balancing amount; FP-01.07 forbids only explicit zero.
    register, _, _ = journal_ok(tmp_path / "valid", journal_txn(
        " Assets:Cash  3 EUR\n Equity:Opening  -3 EUR\n Zero\n"))
    assert register_quantities(register) == Counter({("Assets:Cash", Decimal("3"), "EUR"): 1,
                                                   ("Equity:Opening", Decimal("-3"), "EUR"): 1,
                                                   ("Zero", Decimal("0"), "EUR"): 1})
    invalid = [
        " Assets:Cash  3 EUR\n Equity:Opening  -2 EUR\n",
        " Assets:Cash  3 EUR\n Equity:Opening  -3 USD\n",
        " Assets:Cash  2 ACME @ 3 EUR\n Equity:Opening  -6 USD\n",
        " Assets:Cash  0 EUR\n Equity:Opening\n",
        " Assets:Cash  2 ACME @ -3 EUR\n Equity:Opening\n",
        " Assets:Cash  2 ACME = -6 EUR\n Equity:Opening\n",
        " Assets:Cash  -2 ACME = 6 EUR\n Equity:Opening\n",
        " Assets:Cash  -2 ACME = 0 EUR\n Equity:Opening\n",
        " Assets:Cash  2 EUR @ 3 EUR\n Equity:Opening\n",
        " Assets:Cash  2 EUR = 6 EUR\n Equity:Opening\n",
        " Assets:Cash\n Equity:Opening  3 EUR\n",
        " Assets:Cash  not-a-number EUR\n Equity:Opening\n"]
    for index, postings in enumerate(invalid):
        journal_rejected(tmp_path / str(index), journal_txn(postings))


def test_metadata_retention_and_external_id_uniqueness(tmp_path):
    uuid = "83096c18-5cb8-42b1-93da-cb4c8da64512"
    metadata = (f" # uuid: {uuid}\n # ext-id: invoice 274\n"
                " # tags: project:alpha, travel\n # location: geo:60.25,24.75,15\n"
                " ; paid by card\n ; receipt retained\n")
    rich = journal_txn(header="2024-02-12 (INV-274) 'Business trip", metadata=metadata)
    register, _, _ = journal_ok(tmp_path / "retained", rich)
    assert len(register["transactions"]) == 1
    header = register["transactions"][0]["txn"]
    assert UUID(header["uuid"]) == UUID(uuid)
    assert header["extId"] == "invoice 274"
    assert header["code"] == "INV-274"
    assert header["description"] == "Business trip"
    assert Counter(header["tags"]) == Counter(["project:alpha", "travel"])
    assert Counter(header["comments"]) == Counter(["paid by card", "receipt retained"])
    assert point_coordinates(header["location"]) == {
        "lat": Decimal("60.25"), "lon": Decimal("24.75"), "alt": Decimal("15")}
    declarations = [f" # uuid: {uuid}\n", " # ext-id: receipt\n",
                    " # tags: project:alpha\n", " # location: geo:1,2\n"]
    for index, declaration in enumerate(declarations):
        journal_rejected(tmp_path / f"duplicate-{index}", journal_txn(metadata=declaration * 2))
    journal_rejected(tmp_path / "duplicate-tag", journal_txn(metadata=" # tags: travel, travel\n"))
    journal_rejected(tmp_path / "empty-id", journal_txn(metadata=" # ext-id:\n"))
    duplicate_ids = (journal_txn(header="2024-02-12 'keep", metadata=" # ext-id: repeated\n")
                     + journal_txn(header="2024-02-13 'omit", metadata=" # ext-id: repeated\n"))
    register, _, _ = journal_ok(tmp_path / "default", duplicate_ids)
    assert [t["txn"]["extId"] for t in register["transactions"]] == ["repeated", "repeated"]
    journal_rejected(tmp_path / "unique", duplicate_ids, unique=True)
    # Prove the filter selects a real transaction before checking pre-filter validation.
    filtered, _, _ = journal_ok(tmp_path / "filter-baseline", duplicate_ids, filter_description="keep")
    assert len(filtered["transactions"]) == 1
    assert filtered["transactions"][0]["txn"]["description"] == "keep"
    journal_rejected(tmp_path / "before-filter", duplicate_ids, unique=True, filter_description="keep")
    allowed = (rich + journal_txn(header="2024-02-13", metadata=" # ext-id: invoice 275\n")
               + journal_txn(header="2024-02-14") + journal_txn(header="2024-02-15"))
    register, _, _ = journal_ok(tmp_path / "missing-allowed", allowed, unique=True)
    assert len(register["transactions"]) == 4
    assert Counter(t["txn"]["extId"] for t in register["transactions"] if "extId" in t["txn"]) == Counter(["invoice 274", "invoice 275"])


def test_geographic_points_and_boundaries(tmp_path):
    points = [("60.167,24.955", ("60.167", "24.955")),
              ("-12.5,-130.25,123.75", ("-12.5", "-130.25", "123.75")),
              ("90,180,-6378137", ("90", "180", "-6378137")),
              ("-90,-180,0", ("-90", "-180", "0"))]
    for index, (point, expected) in enumerate(points):
        register, _, _ = journal_ok(tmp_path / f"point-{index}", journal_txn(metadata=f" # location: geo:{point}\n"))
        assert len(register["transactions"]) == 1
        location = register["transactions"][0]["txn"]["location"]
        assert point_coordinates(location) == dict(zip(("lat", "lon", "alt"), map(Decimal, expected)))
    invalid = ["90.0001,0", "-90.0001,0", "0,180.0001", "0,-180.0001",
               "0,0,-6378137.001", "60,25;u=10", "60,25;crs=wgs84", "60", "north,25"]
    for index, point in enumerate(invalid):
        journal_rejected(tmp_path / f"invalid-{index}", journal_txn(metadata=f" # location: geo:{point}\n"))


def test_exact_decimal_arithmetic_and_input_bounds(tmp_path):
    journal = (journal_txn(" Assets:Precise  0.1 EUR\n Assets:Precise  0.2 EUR\n Equity:Opening  -0.3 EUR\n")
               + journal_txn(" Assets:Shares  0.1234567890123456789012345678 ACME @ 2 EUR\n Equity:Opening\n", header="2024-02-13"))
    register, balance, identity = journal_ok(tmp_path / "arithmetic", journal)
    assert register_quantities(register) == Counter([
        ("Assets:Precise", Decimal("0.1"), "EUR"), ("Assets:Precise", Decimal("0.2"), "EUR"),
        ("Equity:Opening", Decimal("-0.3"), "EUR"),
        ("Assets:Shares", Decimal("0.1234567890123456789012345678"), "ACME"),
        ("Equity:Opening", Decimal("-0.2469135780246913578024691356"), "EUR")])
    own = {(p["account"], p.get("commodity")): Decimal(p["accountSum"]) for p in balance["balances"]}
    assert own[("Assets:Precise", "EUR")] == Decimal("0.3")
    assert own[("Equity:Opening", "EUR")] == Decimal("-0.5469135780246913578024691356")
    assert ("Assets:Shares", Decimal("0.1234567890123456789012345678"), "ACME",
            Decimal("0.2469135780246913578024691356"), "EUR") in exported_quantities(identity)
    # Test the independent coefficient and fractional-digit limits at legal edges.
    accepted = ["79228162514264337593543950335", "-79228162514264337593543950335",
                "7.9228162514264337593543950335", "0.0000000000000000000000000001"]
    for index, amount in enumerate(accepted):
        places = max(0, -Decimal(amount).as_tuple().exponent)
        reg, _, _ = journal_ok(tmp_path / f"edge-{index}", journal_txn(f" Assets:Cash  {amount} EUR\n Equity:Opening\n"),
                               scale=(places, places))
        assert ("Assets:Cash", Decimal(amount), "EUR") in register_quantities(reg)
    for index, price in enumerate(["79228162514264337593543950335",
                                   "7.9228162514264337593543950335",
                                   "0.0000000000000000000000000001"]):
        for operator in ("@", "="):
            places = max(0, -Decimal(price).as_tuple().exponent)
            reg, _, exported = journal_ok(tmp_path / f"price-edge-{index}-{operator}",
                journal_txn(f" Assets:Shares  1 ACME {operator} {price} EUR\n Equity:Opening\n"), scale=(places, places))
            assert ("Equity:Opening", Decimal("-" + price), "EUR") in register_quantities(reg)
            assert ("Assets:Shares", Decimal("1"), "ACME", Decimal(price), "EUR") in exported_quantities(exported)
    outside = ["79228162514264337593543950336", "-79228162514264337593543950336",
               "7.9228162514264337593543950336", "0.00000000000000000000000000001"]
    for index, amount in enumerate(outside):
        journal_rejected(tmp_path / f"amount-{index}", journal_txn(f" Assets:Cash  {amount} EUR\n Equity:Opening\n"))
        journal_rejected(tmp_path / f"unit-price-{index}", journal_txn(f" Assets:Shares  1 ACME @ {amount.lstrip('-')} EUR\n Equity:Opening\n"))
        journal_rejected(tmp_path / f"total-price-{index}", journal_txn(f" Assets:Shares  1 ACME = {amount.lstrip('-')} EUR\n Equity:Opening\n"))


def test_transaction_times_and_timezone_configuration(tmp_path):
    # UTC expectations are independent civil-time vectors, including both seasons.
    scenarios = [
        ("2024-02-12", 'default-time = 00:00:00, timezone = {}', "2024-02-12T00:00:00Z"),
        ("2024-02-12", 'default-time = 13:14:15, timezone = {}', "2024-02-12T13:14:15Z"),
        ("2024-02-12T08:09:10", 'default-time = 00:00:00, timezone = {}', "2024-02-12T08:09:10Z"),
        ("2024-02-12T08:09:10.123456789+05:30", 'default-time = 00:00:00, timezone = { name = "Europe/Helsinki" }', "2024-02-12T02:39:10.123456789Z"),
        ("2024-02-12T08:09:10-04:00", 'default-time = 00:00:00, timezone = {}', "2024-02-12T12:09:10Z"),
        ("2024-01-15T12:00:00", 'default-time = 00:00:00, timezone = { name = "Europe/Helsinki" }', "2024-01-15T10:00:00Z"),
        ("2024-07-15T12:00:00", 'default-time = 00:00:00, timezone = { name = "Europe/Helsinki" }', "2024-07-15T09:00:00Z"),
        ("2024-01-15T12:00:00", 'default-time = 00:00:00, timezone = { offset = "+02:00" }', "2024-01-15T10:00:00Z"),
        ("2024-07-15T12:00:00", 'default-time = 00:00:00, timezone = { offset = "+02:00" }', "2024-07-15T10:00:00Z"),
        ("2024-07-15", 'default-time = 06:07:08, timezone = { name = "Europe/Helsinki" }', "2024-07-15T03:07:08Z")]
    for index, (header, config, expected) in enumerate(scenarios):
        register, _, _ = journal_ok(tmp_path / f"time-{index}", journal_txn(header=header), timestamp=config)
        assert len(register["transactions"]) == 1
        assert timestamp_instant(register["transactions"][0]["txn"]["timestamp"]) == timestamp_instant(expected)
    for index, header in enumerate(["2023-02-29", "2024-13-01", "2024-02-12T25:00:00",
                                    "2024-02-12T12:60:00", "2024-02-12T12:00:00.1234567891Z"]):
        journal_rejected(tmp_path / f"bad-time-{index}", journal_txn(header=header))
    for index, zone in enumerate(['name = "Europe/Nowhere"', 'offset = "+99:00"', 'name = "UTC", offset = "+02:00"']):
        journal_rejected(tmp_path / f"bad-zone-{index}", journal_txn(),
                         timestamp='default-time = 00:00:00, timezone = { ' + zone + ' }')


def test_unnamed_commodity_permission_and_separate_balances(tmp_path):
    named = journal_txn()
    unnamed = journal_txn(" Assets:Cash  7.5\n Equity:Opening\n", header="2024-02-13")
    combined = named + unnamed
    expected = {("Assets:Cash", "EUR"): Decimal("3"), ("Equity:Opening", "EUR"): Decimal("-3"),
                ("Assets:Cash", None): Decimal("7.5"), ("Equity:Opening", None): Decimal("-7.5")}
    for label, options in [("no-chart", {}), ("explicit-permission", {"chart": ["EUR"], "permit": True})]:
        register, balance, _ = journal_ok(tmp_path / label, combined, **options)
        assert len(register["transactions"]) == 2
        assert {(p["account"], p.get("commodity")): Decimal(p["accountSum"]) for p in balance["balances"]} == expected
    for label, options in [("chart-default", {"chart": ["EUR"]}),
                           ("chart-refusal", {"chart": ["EUR"], "permit": False})]:
        register, _, _ = journal_ok(tmp_path / (label + "-valid"), named, **options)
        assert ("Assets:Cash", Decimal("3"), "EUR") in register_quantities(register)
        journal_rejected(tmp_path / label, combined, **options)
