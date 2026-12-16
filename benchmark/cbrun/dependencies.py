"""Export declared downloads and serve explicitly supplied, verified files."""
from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .supply import SupplyError, case_files, load_manifest
from .supply_proxy import Entry, ProxyHub
from .supply_store import Store


def _metadata(node):
    if isinstance(node, list):
        for item in node:
            yield from _metadata(item)
    elif isinstance(node, dict):
        if isinstance(node.get("sha256"), str):
            yield node
        for item in node.values():
            yield from _metadata(item)


def inventory(case_dir: Path, manifest: dict) -> list[dict]:
    env = case_dir / "source" / "env"
    details = {}
    for path in sorted(env.glob("*.json")):
        for item in _metadata(json.loads(path.read_text(encoding="utf-8"))):
            fields = details.setdefault(item["sha256"], {})
            for key in ("name", "version", "kind", "architecture", "file"):
                if key in item:
                    fields[key] = item[key]
    rows = []
    for spec in case_files(manifest, case_dir):
        filename = Path(unquote(urlsplit(spec.url).path)).name
        rows.append(dict(filename=filename, url=spec.url, sha256=spec.sha256,
                         size=spec.size, **details.get(spec.sha256, {})))
    return rows


@contextmanager
def local_downloads(case_dir: Path, directory: Path):
    """Supply only files the operator explicitly placed in a dedicated directory."""
    rows = inventory(case_dir, load_manifest())
    with tempfile.TemporaryDirectory(prefix="cbrun-inputs-") as tmp:
        store = Store(Path(tmp))
        supplied = {}
        for path in sorted(directory.iterdir()):
            matches = [r for r in rows if path.name in (r["filename"], r["sha256"])]
            if not path.is_file() or len({r["sha256"] for r in matches}) != 1:
                raise SupplyError(f"{path}: unknown or ambiguous input for {case_dir.name}")
            spec = matches[0]
            with path.open("rb") as src, store.writer(
                expect_sha256=spec["sha256"], expect_size=spec["size"], label=str(path)
            ) as dst:
                shutil.copyfileobj(src, dst)
            for row in matches:
                supplied[row["url"]] = Entry("GET", row["url"], "", 200,
                                             spec["sha256"], dst.size)
            print(f"[cbrun] verified {path.name} ({spec['sha256']})", flush=True)
        if not supplied:
            raise SupplyError(f"{directory}: no local downloads supplied")
        session = ProxyHub(store).session("record", case_dir.name,
                                          declared_urls=[r["url"] for r in rows])
        try:
            session.local_downloads = supplied
            yield session
            session.raise_for_violations()
            unused = set(supplied) - {e.url for e in session.recorded.values()}
            if unused:
                raise SupplyError(f"Installer did not request local downloads: {sorted(unused)}")
        finally:
            session.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", action="append", help="Limit to a case ID (repeatable)")
    args = parser.parse_args()
    manifest = load_manifest()
    root = Path(__file__).resolve().parents[1] / "cases"
    selected = args.case or sorted(manifest["cases"])
    if set(selected) - manifest["cases"].keys():
        parser.error("Unknown case ID")
    print(json.dumps({cid: inventory(root / cid, manifest) for cid in selected}, indent=2))


if __name__ == "__main__":
    main()
