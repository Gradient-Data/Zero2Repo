"""Rejudge must reject damaged archives before touching an image or scoring."""

from pathlib import Path

import pytest

from cbrun.recipe_image import deliverable_fingerprint, environment_fingerprint
from cbrun.rejudge import main
from cbrun.workspace import MANIFEST, record_workspace, verify_workspace


def test_incomplete_archive_is_not_a_failed_solution(tmp_path, capsys):
    archive = tmp_path / "export"
    app = archive / "app"
    cli = app / "node_modules" / "tool" / "dist" / "cli.js"
    cli.parent.mkdir(parents=True)
    cli.write_text("export default 1")
    (app / "app").mkdir()
    record_workspace(app)
    verify_workspace(app, required=True)
    cli.unlink()
    for workspace in (app, archive):
        out = tmp_path / "out"
        assert main(["--workspace", str(workspace), "--out", str(out), "--case", "case012"]) == 2
        assert "node_modules/tool/dist/cli.js" in capsys.readouterr().out
        assert not out.exists()


def test_manifest_covers_links_content_and_executable_bits(tmp_path):
    app = tmp_path / "app"
    app.mkdir()
    tool = app / "tool"
    tool.write_text("old")
    tool.chmod(0o755)
    link = app / "link"
    link.symlink_to("../outside")
    record_workspace(app)
    (tmp_path / "outside").write_text("external")
    verify_workspace(app)
    tool.chmod(0o644)
    with pytest.raises(ValueError, match="changed.*tool"):
        verify_workspace(app)
    tool.chmod(0o755)
    tool.write_text("new")
    link.unlink()
    link.symlink_to("tool")
    (app / "extra").mkdir()
    with pytest.raises(ValueError, match="added.*extra.*changed.*link.*tool"):
        verify_workspace(app)


def test_missing_or_invalid_manifest(tmp_path):
    app = tmp_path / "app"
    app.mkdir()
    with pytest.warns(UserWarning, match="unverified"):
        verify_workspace(app)
    with pytest.raises(ValueError, match="Missing workspace manifest"):
        verify_workspace(app, required=True)
    (tmp_path / MANIFEST).write_text("{}")
    with pytest.raises(ValueError, match="Invalid workspace manifest"):
        verify_workspace(app)


def test_install_script_invalidates_both_images(tmp_path):
    import shutil

    case = tmp_path / "case038"
    shutil.copytree(Path(__file__).resolve().parents[2] / "cases" / case.name, case)
    before = environment_fingerprint(case), deliverable_fingerprint(case)
    with (case / "source/env/install.py").open("a") as stream:
        stream.write("\n# Changed installer\n")
    assert environment_fingerprint(case) != before[0]
    assert deliverable_fingerprint(case) != before[1]
