# feature: F02
"""Public journal storage and setup command acceptance tests."""
from collections import Counter
from decimal import Decimal
from pathlib import Path

from _helpers import git_commit, git_init, read_json, read_text, read_toml, run_checked, run_command, write_text
from F01_helpers import journal_txn, register_quantities, timestamp_instant


BIN = Path.cwd() / "target/release/zelquora"


def config(path, storage):
    return write_text(path, f'''[kernel]
strict = false
audit = {{ mode = false, hash = "SHA-256" }}
timestamp = {{ default-time = 00:00:00, timezone = {{}} }}
input = {storage}
[transaction]
accounts = {{ path = "none" }}
commodities = {{ path = "none" }}
tags = {{ path = "none" }}
[report]
report-timezone = "UTC"
scale = {{ min = 0, max = 28 }}
formats = ["json"]
accounts = []
targets = ["register"]
balance = {{ title = "Balance", type = "flat" }}
balance-group = {{ title = "Groups", group-by = "month" }}
register = {{ title = "Register" }}
[export]
targets = []
equity = {{ equity-account = "Equity:Opening" }}
''')


def invoke(cwd, cfg, *args):
    return run_command([str(BIN), "--config", str(cfg), *args], cwd=cwd)


def report(cwd, cfg, *args):
    output = cwd / "result.reg.json"
    if output.exists():
        output.unlink()
    result = invoke(cwd, cfg, *args, "--output.dir", str(cwd), "--output.prefix", "result")
    assert result.returncode == 0, (result.stdout, result.stderr)
    return register_quantities(read_json(output))


def reject(result, *, code=1):
    assert result.returncode == code, (result.returncode, result.stdout, result.stderr)
    assert result.stderr.strip(), (result.stdout, result.stderr)


def expected_postings(*accounts):
    # PRD: "Read a single journal file or all files with the selected extension
    # recursively beneath a filesystem journal directory." Also retain original
    # quantities (FP-01.03): names alone cannot establish that content was read.
    result = Counter()
    for account, amount in accounts:
        amount = Decimal(amount)
        result[(account, amount, "EUR")] += 1
        result[("Equity:Opening", -amount, "EUR")] += 1
    return result


def test_filesystem_storage(tmp_path):
    cfg = config(tmp_path / "conf/config.toml", '{ storage = "fs", fs = { path = "../data", dir = "txns", ext = "txn" } }')
    write_text(tmp_path / "data/txns/one.txn", journal_txn(" Assets:One  3 EUR\n Equity:Opening\n"))
    write_text(tmp_path / "data/txns/nested/two.txn", journal_txn(" Assets:Two  5 EUR\n Equity:Opening\n"))
    write_text(tmp_path / "data/txns/nested/ignored.txt", journal_txn(" Assets:Ignored  7 EUR\n Equity:Opening\n"))
    quantities = report(tmp_path, cfg)
    assert quantities == expected_postings(("Assets:One", "3"), ("Assets:Two", "5"))
    quantities = report(tmp_path, cfg, "--input.file", "data/txns/one.txn")
    assert quantities == expected_postings(("Assets:One", "3"))
    # A command-line filesystem root is relative to the configuration file, not the cwd.
    # FP-02.01/.03/.06: each CLI component selects the actual source bytes.
    write_text(tmp_path / "cli-root/txns/nested/override.alt", journal_txn(" Assets:Override  8 EUR\n Equity:Opening\n"))
    write_text(tmp_path / "cli-root/txns/not-nested.alt", journal_txn(" Assets:Outside  11 EUR\n Equity:Opening\n"))
    write_text(tmp_path / "cli-root/txns/nested/other.txn", journal_txn(" Assets:WrongExt  13 EUR\n Equity:Opening\n"))
    quantities = report(tmp_path, cfg, "--input.fs.path", "../cli-root", "--input.fs.dir", "txns/nested", "--input.fs.ext", "alt")
    assert quantities == expected_postings(("Assets:Override", "8"))
    reject(invoke(tmp_path, cfg, "--input.file", "missing.txn"))
    bad = write_text(tmp_path / "bad.toml", "[invalid\n")
    reject(invoke(tmp_path, bad))
    charts = tmp_path / "conf/charts"
    for name, values in (("accounts", '["Assets:One", "Equity:Opening"]'),
                         ("commodities", '["EUR", "USD"]'), ("tags", '[]')):
        write_text(charts / (name + ".toml"), name + " = " + values + "\n")
    text = read_text(cfg).replace("strict = false", "strict = true")
    for name in ("accounts", "commodities", "tags"):
        text = text.replace(name + ' = { path = "none" }', name + ' = { path = "charts/' + name + '.toml" }')
    text = text.replace('[report]\n', '[price]\ndb-path = "prices.db"\nlookup-type = "txn-time"\n[report]\ncommodity = "USD"\n')
    write_text(cfg, text)
    write_text(tmp_path / "conf/prices.db", "P 2020-01-01 EUR 2 USD\n")
    write_text(tmp_path / "override.db", "P 2020-01-01 EUR 4 USD\n")
    selected = ("--input.file", "data/txns/one.txn")
    for extra, expected in (((), "6"), (("--pricedb", "override.db"), "12")):
        report(tmp_path, cfg, *selected, *extra)
        postings = read_json(tmp_path / "result.reg.json")["transactions"][0]["postings"]
        posting = next(p for p in postings if p["account"] == "Assets:One")
        assert posting["commodity"] == "USD"
        assert Decimal(posting["runningTotal"]) == Decimal(expected)


def test_git_storage(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git_init("git", repo, cwd=tmp_path)
    path = repo / "ledger/nested/a.alt"
    second_path = repo / "ledger/b.alt"
    write_text(second_path, journal_txn(" Assets:Additional  6 EUR\n Equity:Opening\n"))
    write_text(repo / "outside/b.alt", journal_txn(" Assets:Outside  8 EUR\n Equity:Opening\n"))
    write_text(repo / "ledger/b.txn", journal_txn(" Assets:Ignored  9 EUR\n Equity:Opening\n"))
    write_text(path, journal_txn(" Assets:Committed  3 EUR\n Equity:Opening\n"))
    commit = git_commit("git", repo, "first", cwd=tmp_path, name="Tester", email="test@example.org")
    run_checked(["git", "-C", str(repo), "tag", "first"], cwd=tmp_path)
    write_text(path, journal_txn(" Assets:Later  4 EUR\n Equity:Opening\n"))
    later = git_commit("git", repo, "second", cwd=tmp_path, name="Tester", email="test@example.org")
    write_text(path, journal_txn(" Assets:Working  9 EUR\n Equity:Opening\n"))
    cfg = config(tmp_path / "conf/config.toml", '{ storage = "git", git = { repo = "../repo/.git", dir = "ledger", ext = "alt", ref = "HEAD" } }')
    assert report(tmp_path, cfg) == expected_postings(("Assets:Later", "4"), ("Assets:Additional", "6"))
    # The selected revision, not HEAD and not the working tree, supplies the journal.
    tagged = config(tmp_path / "conf/tagged.toml", '{ storage = "git", git = { repo = "../repo/.git", dir = "ledger", ext = "alt", ref = "first" } }')
    assert report(tmp_path, tagged) == expected_postings(("Assets:Committed", "3"), ("Assets:Additional", "6"))
    args = ["--input.git.repository", str(repo / ".git"), "--input.git.dir", "ledger", "--input.git.ext", "alt", "--input.git.commit", commit]
    assert report(tmp_path, cfg, *args) == expected_postings(("Assets:Committed", "3"), ("Assets:Additional", "6"))
    args[1] = "../repo/.git"
    assert report(tmp_path, cfg, *args) == expected_postings(("Assets:Committed", "3"), ("Assets:Additional", "6"))
    by_ref = args[:-2] + ["--input.git.ref", "first"]
    assert report(tmp_path, cfg, *by_ref) == expected_postings(("Assets:Committed", "3"), ("Assets:Additional", "6"))
    by_ref[-1] = "HEAD"
    assert report(tmp_path, tagged, *by_ref) == expected_postings(("Assets:Later", "4"), ("Assets:Additional", "6"))
    args[-1] = later
    assert report(tmp_path, cfg, *args) == expected_postings(("Assets:Later", "4"), ("Assets:Additional", "6"))
    args[-1] = commit
    root_cfg = config(tmp_path / "conf/root.toml", '{ storage = "git", git = { repo = "../repo", dir = "ledger", ext = "alt", ref = "first" } }')
    first_entries = expected_postings(("Assets:Committed", "3"), ("Assets:Additional", "6"))
    assert report(tmp_path, root_cfg) == first_entries
    assert report(tmp_path, cfg, args[0], "../repo", *args[2:]) == first_entries
    # A real commit from an unrelated repository has valid syntax but is unavailable here.
    other = tmp_path / "other"
    other.mkdir()
    git_init("git", other, cwd=tmp_path)
    write_text(other / "ledger/other.alt", journal_txn(" Assets:Other  1 EUR\n Equity:Opening\n"))
    foreign = git_commit("git", other, "unrelated", cwd=tmp_path, name="Tester", email="test@example.org")
    reject(invoke(tmp_path, cfg, *args[:-1], foreign))
    reject(invoke(tmp_path, cfg, *args[:-1], "not-a-commit"))
    reject(invoke(tmp_path, cfg, "--input.git.repository", "missing", "--input.git.dir", "ledger", "--input.git.ext", "alt", "--input.git.ref", "HEAD"))
    path.unlink()
    second_path.unlink()
    empty = git_commit("git", repo, "empty journal", cwd=tmp_path, name="Tester", email="test@example.org")
    args[-1] = empty
    reject(invoke(tmp_path, cfg, *args))


def test_configuration_precedence_and_combinations(tmp_path):
    # The configured Git section could complete a partial command line; the PRD still requires the flags.
    cfg = config(tmp_path / "config.toml", '{ storage = "fs", fs = { path = ".", dir = "configured", ext = "txn" }, '
                 'git = { repo = "repo/.git", dir = "ledger", ext = "txn", ref = "HEAD" } }')
    write_text(tmp_path / "configured/a.txn", journal_txn(" Assets:Configured  3 EUR\n Equity:Opening\n"))
    write_text(tmp_path / "other/a.txn", journal_txn(" Assets:Override  5 EUR\n Equity:Opening\n"))
    assert report(tmp_path, cfg) == expected_postings(("Assets:Configured", "3"))
    assert report(tmp_path, cfg, "--input.fs.path", ".", "--input.fs.dir", "other", "--input.fs.ext", "txn") == expected_postings(("Assets:Override", "5"))
    # A real repository makes the complete Git selection succeed, so each refusal
    # below is caused by the incomplete or conflicting combination itself.
    repo = tmp_path / "repo"
    repo.mkdir()
    git_init("git", repo, cwd=tmp_path)
    write_text(repo / "ledger/a.txn", journal_txn(" Assets:Git  7 EUR\n Equity:Opening\n"))
    commit = git_commit("git", repo, "ledger", cwd=tmp_path, name="Tester", email="test@example.org")
    location = ("--input.git.repository", "repo")
    fields = ("--input.git.dir", "ledger", "--input.git.ext", "txn")
    for selector in (("--input.git.ref", "HEAD"), ("--input.git.commit", commit)):
        assert report(tmp_path, cfg, *location, *fields, *selector) == expected_postings(("Assets:Git", "7"))
    for args in (["--output.dir", "."], ["--output.prefix", "x"],
                 ["--input.fs.path", "."], ["--input.fs.ext", "txn"],
                 ["--input.fs.path", ".", "--input.fs.dir", "configured"],
                 ["--input.fs.path", ".", "--input.fs.ext", "txn"],
                 [*location],
                 ["--input.file", "configured/a.txn", "--input.fs.dir", "other"],
                 ["--input.git.ref", "HEAD", "--input.git.commit", commit]):
        reject(invoke(tmp_path, cfg, *args), code=2)
    for selector in (("--input.git.ref", "HEAD"), ("--input.git.commit", commit)):
        for partial in ((), fields[:2], fields[2:]):
            reject(invoke(tmp_path, cfg, *location, *partial, *selector), code=2)
    reject(invoke(tmp_path, cfg, *location, *fields), code=2)
    reject(invoke(tmp_path, cfg, *location, *fields, "--input.git.ref", "HEAD", "--input.git.commit", commit), code=2)


def test_setup_commands(tmp_path):
    result = run_command([str(BIN), "new", "book"], cwd=tmp_path)
    assert result.returncode == 0, (result.stdout, result.stderr)
    cfg = tmp_path / "book/conf/zelquora.toml"
    settings = read_toml(cfg)
    # Disabled valuation is read from the stated field (absent means disabled);
    # every other starter value is judged by its effect on the run below.
    assert settings.get("price", {}).get("lookup-type", "none") == "none"
    result = invoke(tmp_path, cfg)
    assert result.returncode == 0, (result.stdout, result.stderr)
    journal = (journal_txn(" Assets:Uncharted  3 EUR\n Equity:Opening\n",
                           header="2024-02-12", metadata=" # ext-id: repeated\n") +
               journal_txn(" Assets:Uncharted  2 EUR\n Equity:Opening\n",
                           header="2024-02-13T23:30:00Z", metadata=" # ext-id: repeated\n"))
    journal_path = write_text(tmp_path / "book/txns/behavior.txn", journal)
    write_text(tmp_path / "book/txns/price.db", "P 2020-01-01 EUR 2 CAD\n")
    result = invoke(tmp_path, cfg, "--input.file", str(journal_path), "--output.dir", str(tmp_path),
                    "--output.prefix", "defaults", "--formats", "json", "--reports", "register", "--accounts", "")
    assert result.returncode == 0, (result.stdout, result.stderr)
    # Uncharted names, repeated ext-ids and missing UUIDs succeed: strict, uniqueness and audit are off.
    # The machine zone differs from UTC, so midnight UTC and the UTC report day are observable.
    register = read_json(tmp_path / "defaults.reg.json")
    entries = register["transactions"]
    assert len(entries) == 2
    assert not any(name in item for item in register.get("metadata", {}).get("items", [])
                   for name in ("TxnSetChecksum", "AccountSelectorChecksum"))
    assert timestamp_instant(entries[0]["txn"]["timestamp"]) == Decimal("1707696000")
    assert entries[0]["displayTime"][:10] == "2024-02-12"
    assert entries[1]["displayTime"][:10] == "2024-02-13"
    assert all("rate" not in p and p["commodity"] == "EUR" for e in entries for p in e["postings"])
    assert register_quantities({"transactions": entries})[("Assets:Uncharted", Decimal(3), "EUR")] == 1
    posting = next(p for p in entries[0]["postings"] if p["account"] == "Assets:Uncharted")
    assert posting["commodity"] == "EUR"
    assert Decimal(posting["runningTotal"]) == Decimal(3)
    # FP-02.04: existing destinations are refused, without overwriting contents.
    before = {str(p.relative_to(cfg.parent.parent)): p.read_bytes()
              for p in cfg.parent.parent.rglob('*') if p.is_file()}
    reject(run_command([str(BIN), "new", "book"], cwd=tmp_path))
    assert {str(p.relative_to(cfg.parent.parent)): p.read_bytes()
            for p in cfg.parent.parent.rglob('*') if p.is_file()} == before
    already = tmp_path / "already"
    already.mkdir()
    reject(run_command([str(BIN), "new", "already"], cwd=tmp_path))
    assert list(already.iterdir()) == []
    for existing in ("conf", "txns"):
        directory = tmp_path / existing
        directory.mkdir()
        reject(run_command([str(BIN), "init"], cwd=directory.parent))
        directory.rmdir()
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    result = run_command([str(BIN), "init"], cwd=fresh)
    assert result.returncode == 0, (result.stdout, result.stderr)
    result = invoke(fresh, fresh / "conf/zelquora.toml")
    assert result.returncode == 0, (result.stdout, result.stderr)
