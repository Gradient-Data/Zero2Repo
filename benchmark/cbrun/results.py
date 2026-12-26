"""Trial result schema, summary aggregation and reward-matrix rendering."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

from .limits import TerminalStatus
from .state import atomic_json

__all__ = ["TrialResult", "write_summary", "format_reward_matrix"]


@dataclass
class TrialResult:
    """Outcome of a single (case, backend, model) trial."""

    case_id: str
    backend: str
    model: str
    reward: float
    terminal_status: str  # TerminalStatus value
    judge_error: str | None = None
    agent_exit_code: int | None = None
    judge_exit_code: int | None = None
    solve_seconds: float | None = None
    judge_seconds: float | None = None
    deliverable_image: str | None = None
    agent_image: str | None = None
    agent_spec_name: str | None = None
    agent_spec_hash: str | None = None
    resolved_model: str | None = None
    run_as: str | None = None
    model_prefix: str | None = None
    env_keys: list[str] = field(default_factory=list)
    setup_ok: bool | None = None
    cli_version: str | None = None
    logs: dict[str, str] = field(default_factory=dict)
    # Reserved for multi-step pipelines; single-final fills passed_steps=[1].
    passed_steps: list[int] = field(default_factory=list)
    failed_step: int | None = None
    error: str | None = None
    denylist_violation: str | None = None
    denylist_warnings: list[str] = field(default_factory=list)
    denylist_fix_attempts: int = 0
    denylist_enforced: bool = False
    started_at: str | None = None
    finished_at: str | None = None
    agent_image_id: str | None = None
    deliverable_image_id: str | None = None
    platform: str | None = None
    test_files: dict[str, str] = field(default_factory=dict)
    test_count: int | None = None
    test_errors: int | None = None
    reference_verified: bool = False
    failed_tests: list[str] = field(default_factory=list)
    artifact_errors: list[str] = field(default_factory=list)
    provenance: dict = field(default_factory=dict)
    reasoning_effort: str | None = None
    judge_timeout_sec: float | None = None
    agent_timeout_sec: float | None = None
    host_arch: str | None = None
    emulated: bool | None = None
    infra_signals: dict[str, int] = field(default_factory=dict)
    # Opens of banned-implementation files and monitor interference, per round.
    access_events: list[dict] = field(default_factory=list)
    access_rounds_stopped: int = 0
    run_valid: bool = True
    invalid_reason: str | None = None
    substrates_missing: list[str] = field(default_factory=list)
    token_usage: dict = field(default_factory=dict)
    # Hostnames blocked via /etc/hosts during solve (empty with --no-block-github).
    blocked_hosts: list[str] = field(default_factory=list)
    # Post-trial transcript behaviour scan (``transcript_scan``). Informational:
    # never changes reward; a human reviews trials with ``needs_review``.
    needs_review: bool = False
    transcript_scan: dict = field(default_factory=dict)
    # Full-suite runs only: the solve went through the supply proxy; lists the
    # requests it refused (code hosts) and TLS handshakes clients rejected.
    supply_proxy: dict = field(default_factory=dict)
    # Captured when the solve ends, before any diagnostic replay.
    submitted: bool | None = None

    def to_dict(self) -> dict:
        return {**asdict(self), "score_status": self.score_status,
                "verified_reward": self.reward if self.score_status == "verified" else None}

    @property
    def score_status(self) -> str:
        """Separate raw reward from results eligible for release."""
        if not self.run_valid or self.judge_error or self.artifact_errors or self.error:
            return "invalid"
        if self.emulated is not False or self.needs_review or self.test_errors:
            return "review"
        if not self.reference_verified or self.test_errors is None or not self.test_count:
            return "unverified"
        if self.reward not in (0.0, 1.0) or self.judge_exit_code != 0 or self.setup_ok is not True:
            return "invalid"
        if self.terminal_status not in ("completed", "timeout"):
            return "invalid"
        # A failed assertion can originate in a fixture or a missing artifact.
        # The runner cannot certify causal attribution from counts alone.
        if self.reward == 0:
            return "review"
        if self.reward == 1 and self.failed_tests:
            return "invalid"
        return "verified"

    @property
    def passed(self) -> bool:
        return self.reward >= 1.0


def write_summary(results: list[TrialResult], out_dir: Path) -> Path:
    """Write ``summary.json`` and return its path."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "trials": [r.to_dict() for r in results],
        "aggregate": _aggregate(results),
    }
    path = out_dir / "summary.json"
    atomic_json(path, payload)
    return path


def _aggregate(results: list[TrialResult]) -> dict:
    total = len(results)
    passed = sum(1 for r in results if r.passed)
    by_status: dict[str, int] = {}
    for status in TerminalStatus:
        by_status[status.value] = sum(1 for r in results if r.terminal_status == status.value)
    judge_errors = sum(1 for r in results if r.judge_error)
    invalid = [r for r in results if not r.run_valid]
    all_valid = [r for r in results if r.run_valid and not r.judge_error
                 and not r.test_errors and not r.artifact_errors and not r.error]
    verified = [r for r in results if r.score_status == "verified"]
    native_valid = [r for r in all_valid if not r.emulated]
    return {
        "total": total,
        "verified_trials": len(verified),
        "verified_reward_mean": sum(r.reward for r in verified) / total
        if total and len(verified) == total else None,
        "passed": passed,
        "reward_mean": (sum(r.reward for r in results) / total) if total and len(all_valid) == total else None,
        "reward_mean_valid": (
            (sum(r.reward for r in native_valid) / len(native_valid)) if native_valid else None
        ),
        "reward_mean_all_valid": (
            (sum(r.reward for r in all_valid) / len(all_valid)) if all_valid else None
        ),
        "terminal_status": by_status,
        "judge_errors": judge_errors,
        "invalid_runs": len(invalid),
        "judge_incomplete": sum(
            1
            for r in results
            if r.invalid_reason and str(r.invalid_reason).startswith("judge:")
        ),
        "emulated_trials": sum(1 for r in results if r.emulated),
        "needs_review_trials": sum(1 for r in results if r.needs_review),
        "token_usage": _aggregate_usage([r.token_usage for r in results]),
    }


_USAGE_KEYS = (
    "input_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "cache_write_1h_tokens",
    "output_tokens",
    "reasoning_tokens",
    "total_tokens",
)


def _aggregate_usage(records: list[dict]) -> dict:
    """Sum per-trial token usage and cost; incomplete and unpriced trials are counted."""
    out: dict = {key: 0 for key in _USAGE_KEYS}
    cost = 0.0
    for record in records:
        for key in _USAGE_KEYS:
            value = record.get(key) if record else None
            if isinstance(value, int):
                out[key] += value
        value = (record or {}).get("cost_usd")
        if isinstance(value, (int, float)):
            cost += value
    out["cost_usd"] = round(cost, 6)
    out["incomplete_trials"] = sum(1 for record in records if not (record or {}).get("complete"))
    out["unpriced_trials"] = sum(
        1 for record in records if not isinstance((record or {}).get("cost_usd"), (int, float))
    )
    return out


def format_reward_matrix(results: list[TrialResult]) -> str:
    """Render a compact case x backend reward matrix as text."""
    if not results:
        return "(no trials)"
    cases = sorted({r.case_id for r in results})
    backends = sorted({r.backend for r in results})
    cell: dict[tuple[str, str], TrialResult] = {(r.case_id, r.backend): r for r in results}

    col_w = max(12, max(len(b) for b in backends))
    case_w = max(len("case"), max(len(c) for c in cases))
    header = "case".ljust(case_w) + "  " + "  ".join(b.ljust(col_w) for b in backends)
    lines = [header, "-" * len(header)]
    for c in cases:
        row = [c.ljust(case_w)]
        for b in backends:
            r = cell.get((c, b))
            if r is None:
                token = "-"
            else:
                if not r.run_valid:
                    signal = (r.invalid_reason or "infra").split(":", 1)[-1]
                    token = f"INFRA({signal})"
                elif r.test_errors:
                    token = f"REVIEW({r.test_errors} errors)"
                elif r.judge_error:
                    token = "JUDGE_ERR"
                elif not r.passed:
                    token = f"REVIEW(raw FAIL, {r.terminal_status})"
                else:
                    token = f"PASS({r.terminal_status})"
            if r is not None and r.needs_review:
                token += "*REVIEW"
            row.append(token.ljust(col_w))
        lines.append("  ".join(row))
    if any(r.needs_review for r in results):
        lines.append("*REVIEW: transcript scan flagged the trial (see transcript_scan.json); reward unchanged.")
    return "\n".join(lines)
