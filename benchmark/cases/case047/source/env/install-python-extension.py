#!/usr/bin/env python3
import json
import pathlib
import shutil
import subprocess

metadata = json.loads(subprocess.check_output(
    ["cargo", "metadata", "--offline", "--no-deps", "--format-version", "1"],
    text=True,
))
extensions = [
    (package, target)
    for package in metadata["packages"]
    if package["id"] in metadata["workspace_members"]
    and any(dependency["name"] == "pyo3" for dependency in package["dependencies"])
    for target in package["targets"]
    if "cdylib" in target["kind"]
]
if len(extensions) != 1:
    raise RuntimeError(f"Expected one Python extension, found {len(extensions)}")
package, target = extensions[0]
name = target["name"]
source = pathlib.Path(metadata["target_directory"]) / "debug" / f"lib{name}.so"
destination = pathlib.Path(package["manifest_path"]).parent / f"{name}.so"
shutil.copyfile(source, destination)
