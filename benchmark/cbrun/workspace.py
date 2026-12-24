"""Integrity checks for the exact /app tree used by the original judge."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import warnings
from pathlib import Path

from .state import atomic_json

MANIFEST = "workspace-manifest.json"


def require_app_directory(app: Path) -> None:
    if app.is_symlink() or not app.is_dir():
        raise ValueError(f"Expected an exported application directory at {app}")


def _entries(app: Path) -> dict[str, str]:
    require_app_directory(app)
    entries = {}

    def visit(directory: Path) -> None:
        for path in directory.iterdir():
            key = path.relative_to(app).as_posix()
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode):
                entries[key] = "link:" + os.readlink(path)
            elif stat.S_ISDIR(mode):
                entries[key] = "directory"
                visit(path)
            elif stat.S_ISREG(mode):
                hasher = hashlib.sha256()
                with path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        hasher.update(chunk)
                entries[key] = f"file:{mode & 0o111:o}:{hasher.hexdigest()}"
            else:
                raise ValueError(f"Unsupported workspace entry: {key!r}")

    visit(app)
    return entries


def record_workspace(app: Path) -> None:
    """Keep the inventory outside the submitted tree and out of the judge."""
    atomic_json(app.parent / MANIFEST, {"version": 1, "entries": _entries(app)})


def verify_workspace(app: Path, *, required: bool = False) -> None:
    require_app_directory(app)
    manifest = app.parent / MANIFEST
    if manifest.is_symlink():
        raise ValueError(f"Refusing linked workspace manifest: {manifest}")
    if not manifest.exists():
        if required:
            raise ValueError(f"Missing workspace manifest: {manifest}")
        warnings.warn(f"No workspace manifest at {manifest}. Archive integrity is unverified.",
                      stacklevel=2)
        return
    data = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("entries"), dict):
        raise ValueError(f"Invalid workspace manifest: {manifest}")
    expected = data["entries"]
    actual = _entries(app)
    differences = []
    for label, keys in (
        ("missing", expected.keys() - actual.keys()),
        ("added", actual.keys() - expected.keys()),
        ("changed", {k for k in expected.keys() & actual.keys() if expected[k] != actual[k]}),
    ):
        if keys:
            differences.append(f"{label} ({len(keys)}): {sorted(keys)[:5]!r}")
    if differences:
        raise ValueError("Workspace differs from the original submission. Restore the archive. "
                         + " ".join(differences))
