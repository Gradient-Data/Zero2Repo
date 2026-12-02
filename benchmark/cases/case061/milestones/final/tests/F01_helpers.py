# feature: F01
"""Journal CLI observations; failed commands and failed reads never mean absence."""

import json
import re
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, localcontext
from pathlib import Path

from _helpers import read_json, read_text, run_command, write_text


def journal_txn(postings=" Assets:Cash  3 EUR\n Equity:Opening\n", *, header="2024-02-12", metadata=""):
    """Return a journal transaction string, without invoking the product."""
    return header + "\n" + metadata + postings + "\n"


def journal_run(directory, journal, *, timestamp='default-time = 00:00:00, timezone = {}',
                unique=None, chart=None, permit=None, filter_description=None, scale=(28, 28)):
    """Run the real CLI in the product cwd; return process and output prefix.

    Configuration, journal and outputs are isolated in directory. Exit status is
    returned unchanged; launch, IO, decoding and timeout errors propagate.
    chart enables a commodity chart; permit optionally sets its unnamed policy.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    write_text(directory / "journal.txn", journal)
    commodity_path = "none"
    if chart is not None:
        commodity_path = str(directory / "commodities.toml")
        policy = "" if permit is None else f"permit-empty-commodity = {str(permit).lower()}\n"
        write_text(commodity_path, policy + "commodities = " + json.dumps(chart) + "\n")
    ext = "" if unique is None else f"ext-id = {{ unique = {str(unique).lower()} }}\n"
    config = f'''[kernel]
strict = false
audit = {{ mode = false, hash = "SHA-256" }}
{ext}timestamp = {{ {timestamp} }}
input = {{ storage = "fs", fs = {{ dir = ".", ext = "txn" }} }}
[transaction]
accounts = {{ path = "none" }}
commodities = {{ path = "{commodity_path}" }}
tags = {{ path = "none" }}
[report]
report-timezone = "UTC"
scale = {{ min = {scale[0]}, max = {scale[1]} }}
formats = ["json"]
accounts = []
targets = ["register", "balance"]
balance = {{ title = "Balance", type = "flat" }}
balance-group = {{ title = "Groups", group-by = "month" }}
register = {{ title = "Register" }}
[export]
targets = ["identity"]
equity = {{ equity-account = "Equity:Opening" }}
'''
    config_path = write_text(directory / "config.toml", config)
    prefix = directory / "result"
    command = [str(Path.cwd() / "target/release/zelquora"), "--config", str(config_path),
               "--input.file", str(directory / "journal.txn"),
               "--output.dir", str(directory), "--output.prefix", prefix.name]
    if filter_description is not None:
        command += ["--api-filter-def", json.dumps({"txnFilter": {
            "TxnFilterTxnDescription": {"regex": filter_description}}})]
    return run_command(command, cwd=Path.cwd()), prefix


def journal_ok(directory, journal, **options):
    """Return register, balance and identity export after asserting exit zero.

    Any missing/unreadable/malformed output raises rather than returning a sentinel.
    """
    result, prefix = journal_run(directory, journal, **options)
    assert result.returncode == 0, (result.returncode, result.stdout, result.stderr)
    return (read_json(str(prefix) + ".reg.json"),
            read_json(str(prefix) + ".bal.json"),
            read_text(str(prefix) + ".identity.txn"))


def journal_rejected(directory, journal, **options):
    """Assert the public rejection carriers: exit 1 and a diagnostic on stderr."""
    result, _ = journal_run(directory, journal, **options)
    assert result.returncode == 1, (result.returncode, result.stdout, result.stderr)
    assert result.stderr.strip(), "Rejected input must produce a stderr diagnostic"


def register_quantities(register):
    """Return a multiset of (account, exact original amount, commodity) postings."""
    return Counter((p["account"], Decimal(p["amount"]), p.get("commodity"))
                   for t in register["transactions"] for p in t["postings"])


def point_coordinates(location):
    """Read the declared coordinate fields without grading unrelated JSON fields."""
    return {key: Decimal(location[key]) for key in ("lat", "lon", "alt") if key in location}


def exported_quantities(text):
    """Read journal export posting syntax into a multiset including balancing values.

    Headers, metadata and comments are not quantities. Every remaining indented
    line must parse; malformed postings fail immediately. Both price spellings
    and an omitted final balancing amount are accepted journal forms.
    """
    quantities = []
    transaction = []

    def finish():
        if not transaction:
            return
        omitted = [index for index, row in enumerate(transaction) if row[1] is None]
        if omitted:
            assert omitted == [len(transaction) - 1], transaction
            explicit = transaction[:-1]
            commodities = {row[4] for row in explicit}
            assert len(commodities) == 1, transaction
            commodity = commodities.pop()
            with localcontext() as context:
                context.prec = 80
                amount = -sum((row[3] for row in explicit), Decimal(0))
            transaction[-1] = (transaction[-1][0], amount, commodity, amount, commodity)
        quantities.extend(transaction)
        transaction.clear()

    for line in text.splitlines():
        if not line.strip():
            continue
        if not line[0].isspace():
            finish()
            continue
        if line.lstrip().startswith(("#", ";")):
            continue
        fields = line.split(";", 1)[0].split()
        if len(fields) == 1:
            transaction.append((fields[0], None, None, None, None))
            continue
        assert len(fields) >= 2, line
        account, amount = fields[0], Decimal(fields[1])
        commodity = fields[2] if len(fields) > 2 else None
        if len(fields) == 3 or len(fields) == 2:
            value, value_commodity = amount, commodity
        else:
            assert len(fields) == 6 and fields[3] in ("@", "="), line
            price = Decimal(fields[4])
            with localcontext() as context:
                context.prec = 80
                value = amount * price if fields[3] == "@" else price
            value_commodity = fields[5]
        transaction.append((account, amount, commodity, value, value_commodity))
    finish()
    return Counter(quantities)


def timestamp_instant(text):
    """Read the ISO timestamp carrier as exact UTC seconds since the Unix epoch.

    Optional bracketed zone identifiers are display annotations. A malformed
    timestamp fails; nanoseconds are retained independently of datetime precision.
    """
    match = re.fullmatch(r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?(Z|[+-]\d{2}:\d{2})(?:\[[^\]]+\])?', text)
    assert match is not None, text
    seconds, fraction, offset = match.groups()
    base = datetime.fromisoformat(seconds + offset.replace("Z", "+00:00"))
    delta = base.astimezone(timezone.utc) - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return Decimal(delta.days * 86400 + delta.seconds) + Decimal("0." + (fraction or "0"))
