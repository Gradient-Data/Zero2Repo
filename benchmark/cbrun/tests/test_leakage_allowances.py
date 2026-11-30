"""The pre-trial leakage scan honours the lexicon's allowed occurrences (sensitive_term_allowances)."""

import json
import shutil
from pathlib import Path

import pytest

from cbrun.case_checks import check_case_assets as check_case
from coding_bench_harbor._leakage import read_allowances, scan_leakage

FIXTURE = Path(__file__).parent / "fixtures" / "case_widget"


def test_an_allowed_occurrence_is_not_a_leak_but_a_bare_name_is():
    allowances = {"acme": ["acme[-_]blas", r"X-Acme-Remote-Write-Version"]}
    text = "Install acme-blas or acme_blas.\nSend X-Acme-Remote-Write-Version: 2.0\n"
    assert scan_leakage(text, ["Acme", "ACME", "acme"], allowances) == []
    leak = text + "Built on Acme.\n"
    hits = scan_leakage(leak, ["Acme", "acme"], allowances)
    assert [(h.term, h.occurrences) for h in hits] == [("Acme", 1), ("acme", 1)]


def test_an_allowance_shields_only_its_own_term_and_only_within_its_match():
    allowances = {"acme": ["acme-blas"]}
    # another term inside the allowed span is still a leak; so is the term outside it on the same line
    assert [(h.term, h.occurrences) for h in scan_leakage("acme-blas by acmecorp", ["acmecorp"], allowances)] \
        == [("acmecorp", 1)]
    assert scan_leakage("acme-blas wraps acme", ["acme"], allowances)[0].occurrences == 1


def test_without_allowances_every_occurrence_counts():
    assert scan_leakage("acme-blas", ["acme"])[0].occurrences == 1


def test_a_broken_allowance_is_an_error():
    with pytest.raises(ValueError, match="bad pattern"):
        read_allowances({"sensitive_term_allowances": {"acme": ["acme("]}})
    with pytest.raises(ValueError, match="list of patterns"):
        read_allowances({"sensitive_term_allowances": {"acme": "acme-blas"}})


def test_case_check_reads_allowances_from_the_manifest(tmp_path):
    case = tmp_path / "case_widget"
    shutil.copytree(FIXTURE, case)
    manifest_path = case / "source" / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    term = manifest["sensitive_terms"][0]
    contract = next(p for p in (case / "public").glob("*Contract*.md"))
    contract.write_text(contract.read_text() + f"\nUses the {term}-blas provider.\n")
    mine = f"public leakage of {term!r}"
    assert any(mine in e for e in check_case(case))
    manifest["sensitive_term_allowances"] = {term.lower(): [f"{term}-blas"]}
    manifest_path.write_text(json.dumps(manifest))
    assert not any(mine in e for e in check_case(case))
