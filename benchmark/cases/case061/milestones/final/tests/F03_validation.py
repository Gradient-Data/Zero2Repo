# feature: F03
"""Strict validation through the journal and report command."""

import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

from _helpers import read_json, read_text, run_command, write_text
from F01_helpers import exported_quantities, journal_txn, register_quantities


def validation_run(directory, journal, *, accounts, commodities, tags, strict=True,
                   target=None, equity=None, export_equity=True):
    directory.mkdir(parents=True, exist_ok=True)
    for name, values in (("accounts", accounts), ("commodities", commodities), ("tags", tags)):
        write_text(directory / f"{name}.toml", f"{name} = {json.dumps(values)}\n")
    write_text(directory / "journal.txn", journal)
    price = ''
    report_commodity = ''
    if target is not None:
        write_text(directory / "prices.db", f"P 2024-01-01 EUR 2 {target}\n")
        price = '[price]\ndb-path = "prices.db"\nlookup-type = "txn-time"\n'
        report_commodity = f'commodity = "{target}"\n'
    exports = '["equity"]' if equity is not None and export_equity else '[]'
    equity_account = equity if equity is not None else "Equity:Opening"
    config = f'''[kernel]
strict = {str(strict).lower()}
audit = {{ mode = false, hash = "SHA-256" }}
timestamp = {{ default-time = 00:00:00, timezone = {{}} }}
input = {{ storage = "fs", fs = {{ dir = ".", ext = "txn" }} }}
{price}[transaction]
accounts = {{ path = "accounts.toml" }}
commodities = {{ path = "commodities.toml" }}
tags = {{ path = "tags.toml" }}
[report]
report-timezone = "UTC"
{report_commodity}scale = {{ min = 0, max = 28 }}
formats = ["json"]
accounts = []
targets = ["register"]
balance = {{ title = "Balance", type = "flat" }}
balance-group = {{ title = "Groups", group-by = "month" }}
register = {{ title = "Register" }}
[export]
targets = {exports}
equity = {{ equity-account = "{equity_account}", accounts = ["Assets:.*"] }}
'''
    cfg = write_text(directory / "config.toml", config)
    result = run_command([str(Path.cwd() / "target/release/zelquora"), "--config", str(cfg),
                          "--input.file", str(directory / "journal.txn"),
                          "--output.dir", str(directory), "--output.prefix", "result"], cwd=Path.cwd())
    return result, directory


def assert_valid(result, directory, expected):
    assert result.returncode == 0, (result.returncode, result.stdout, result.stderr)
    assert register_quantities(read_json(directory / "result.reg.json")) == expected


def assert_rejected(result):
    assert result.returncode == 1, (result.returncode, result.stdout, result.stderr)
    assert result.stderr.strip(), (result.stdout, result.stderr)


def test_strict_chart_membership(tmp_path):
    accounts = ["Assets:Cash", "Equity:Opening"]
    commodities = ["EUR"]
    tags = ["project:alpha"]
    def scenario(account="Assets:Cash", commodity="EUR", tag="project:alpha"):
        journal = journal_txn(f" {account}  3 {commodity}\n Equity:Opening\n", metadata=f" # tags: {tag}\n")
        expected = Counter([(account, Decimal("3"), commodity),
                            ("Equity:Opening", Decimal("-3"), commodity)])
        return journal, expected

    journal, expected = scenario()
    result, directory = validation_run(tmp_path / "valid", journal, accounts=accounts, commodities=commodities, tags=tags)
    assert_valid(result, directory, expected)
    assert read_json(directory / "result.reg.json")["transactions"][0]["txn"]["tags"] == tags
    for name, kwargs in [("ancestor", {"account": "Assets"}),
                         ("descendant", {"account": "Assets:Cash:Wallet"}),
                         ("commodity", {"commodity": "USD"}),
                         ("tag", {"tag": "project:beta"})]:
        journal, expected = scenario(**kwargs)
        result, _ = validation_run(tmp_path / (name + "-strict"), journal, accounts=accounts, commodities=commodities, tags=tags)
        assert_rejected(result)
        result, directory = validation_run(tmp_path / (name + "-loose"), journal, accounts=accounts, commodities=commodities, tags=tags, strict=False)
        assert_valid(result, directory, expected)
        assert read_json(directory / "result.reg.json")["transactions"][0]["txn"]["tags"] == [kwargs.get("tag", tags[0])]


    # FP-03.01: the named value commodity is used in the transaction too.
    priced = journal_txn(" Assets:Cash  3 EUR @ 2 GBP\n Equity:Opening  -6 EUR @ 1 GBP\n")
    result, directory = validation_run(tmp_path / "priced-valid", priced, accounts=accounts,
                                       commodities=["EUR", "GBP"], tags=tags)
    assert_valid(result, directory, Counter([("Assets:Cash", Decimal(3), "EUR"),
                                             ("Equity:Opening", Decimal(-6), "EUR")]))
    result, _ = validation_run(tmp_path / "priced-uncharted", priced, accounts=accounts,
                               commodities=["EUR"], tags=tags)
    assert_rejected(result)


def test_strict_valuation_and_equity_targets(tmp_path):
    journal = journal_txn()
    accounts = ["Assets:Cash", "Equity:Opening", "Equity:Closing"]
    commodities = ["EUR", "USD"]
    expected = Counter([("Assets:Cash", Decimal("3"), "EUR"), ("Equity:Opening", Decimal("-3"), "EUR")])
    result, directory = validation_run(tmp_path / "valuation-valid", journal, accounts=accounts, commodities=commodities, tags=[], target="USD")
    assert_valid(result, directory, Counter([("Assets:Cash", Decimal("3"), "USD"),
                                             ("Equity:Opening", Decimal("-3"), "USD")]))
    result, _ = validation_run(tmp_path / "valuation-invalid", journal, accounts=accounts, commodities=commodities, tags=[], target="GBP")
    assert_rejected(result)
    # PRD: "With strict mode disabled, accept valid names without requiring chart membership."
    result, directory = validation_run(tmp_path / "valuation-loose", journal, accounts=accounts,
                                       commodities=commodities, tags=[], target="GBP", strict=False)
    assert_valid(result, directory, Counter([("Assets:Cash", Decimal("3"), "GBP"),
                                             ("Equity:Opening", Decimal("-3"), "GBP")]))
    result, directory = validation_run(tmp_path / "equity-valid", journal, accounts=accounts, commodities=commodities, tags=[], equity="Equity:Closing")
    assert_valid(result, directory, expected)
    assert exported_quantities(read_text(directory / "result.equity.txn")) == Counter([
        ("Assets:Cash", Decimal("3"), "EUR", Decimal("3"), "EUR"),
        ("Equity:Closing", Decimal("-3"), "EUR", Decimal("-3"), "EUR")])
    result, _ = validation_run(tmp_path / "equity-invalid", journal, accounts=accounts, commodities=commodities, tags=[], equity="Equity:Missing")
    assert_rejected(result)
    result, directory = validation_run(tmp_path / "equity-loose", journal, accounts=accounts,
                                       commodities=commodities, tags=[], equity="Equity:Missing", strict=False)
    assert_valid(result, directory, expected)
    assert exported_quantities(read_text(directory / "result.equity.txn")) == Counter([
        ("Assets:Cash", Decimal("3"), "EUR", Decimal("3"), "EUR"),
        ("Equity:Missing", Decimal("-3"), "EUR", Decimal("-3"), "EUR")])
    # Only a requested equity export needs its balancing account charted.
    result, directory = validation_run(tmp_path / "equity-unrequested", journal, accounts=accounts, commodities=commodities, tags=[],
                                       equity="Equity:Missing", export_equity=False)
    assert_valid(result, directory, expected)
