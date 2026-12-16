"""Harbor task.toml isolation settings (no case tree required)."""

from __future__ import annotations

import sys
from pathlib import Path

BENCHMARK_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BENCHMARK_ROOT))
sys.path.insert(0, str(BENCHMARK_ROOT.parent / "tools"))

from coding_bench_harbor.adapter import _build_task_toml, _stage_task_files, discover_case  # noqa: E402


def test_task_toml_uses_separate_environment_and_app_artifact() -> None:
    case = discover_case(BENCHMARK_ROOT / "cases" / "case011", require_gt=False)
    doc = _build_task_toml(
        case,
        difficulty="medium",
        agent_timeout_sec=7200.0,
        verifier_timeout_sec=600.0,
        build_timeout_sec=600.0,
        cpus=2,
        memory_mb=4096,
        storage_mb=10240,
    )
    assert "environment_mode" not in doc
    assert doc["verifier"]["environment_mode"] == "separate"
    assert doc["artifacts"] == ["/app"]


def test_harbor_preserves_original_manifest_and_support_files(tmp_path: Path) -> None:
    root = BENCHMARK_ROOT / "cases" / "case011"
    case = discover_case(root, require_gt=False)
    _stage_task_files(case, root, tmp_path)
    original = case.acceptance.acceptance_dir
    staged = tmp_path / "tests" / "final"
    for name in ["test_manifest.json", *case.acceptance.test_manifest["support_files"]]:
        assert (staged / name).read_bytes() == (original / name).read_bytes()
    assert not (tmp_path / "environment" / "final").exists()
