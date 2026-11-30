"""Self-contained leakage scan for source-identity terms.

Vendored into the benchmark package so the public harness does not depend on
internal authoring tools. The optional blacklist lives in each case's
``source/manifest.json`` under ``sensitive_terms``; the occurrences the case's
lexicon allows for a term (a third-party package or a public protocol name that
contains it, say ``<term>-openblas`` or ``X-<Term>-Remote-Write-Version``) live
under ``sensitive_term_allowances``, keyed by the lower-cased term.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class LeakageHit:
    term: str
    occurrences: int


def read_allowances(manifest: Mapping) -> dict[str, tuple[str, ...]]:
    """``sensitive_term_allowances`` of a manifest: lower-cased term -> regex patterns.

    A malformed field or a pattern that does not compile is an error: a broken
    allowance must not silently widen or narrow what the scan accepts.
    """
    raw = manifest.get("sensitive_term_allowances") or {}
    if not isinstance(raw, Mapping):
        raise ValueError("sensitive_term_allowances must be an object of term -> [pattern, ...]")
    out: dict[str, tuple[str, ...]] = {}
    for term, patterns in raw.items():
        if not isinstance(patterns, list) or not all(isinstance(p, str) and p for p in patterns):
            raise ValueError(f"sensitive_term_allowances[{term!r}] must be a list of patterns")
        for pattern in patterns:
            try:
                re.compile(pattern, re.IGNORECASE)
            except re.error as exc:
                raise ValueError(f"sensitive_term_allowances[{term!r}]: bad pattern {pattern!r}: {exc}") from exc
        out[str(term).lower()] = tuple(patterns)
    return out


def scan_leakage(
    text: str,
    blacklist: list[str],
    allowances: Mapping[str, Sequence[str]] | None = None,
) -> list[LeakageHit]:
    """Match identities at identifier boundaries, not inside unrelated words.

    Qualified names and URLs still match verbatim; punctuation is preserved.
    An occurrence lying wholly inside a match of one of the term's allowed
    patterns on the same line is not a leak (the lexicon's per-occurrence
    allowance; case-insensitive like the term match). Every other occurrence is.
    """
    allowed = {str(k).lower(): [re.compile(p, re.IGNORECASE) for p in v] for k, v in (allowances or {}).items()}
    lines = text.splitlines() or [text]
    hits: list[LeakageHit] = []
    for term in blacklist:
        if not term:
            continue
        pattern = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.IGNORECASE)
        shields = allowed.get(term.lower(), [])
        count = 0
        for line in lines:
            spans = [m.span() for shield in shields for m in shield.finditer(line)]
            for match in pattern.finditer(line):
                if not any(start <= match.start() and match.end() <= end for start, end in spans):
                    count += 1
        if count:
            hits.append(LeakageHit(term=term, occurrences=count))
    return hits
