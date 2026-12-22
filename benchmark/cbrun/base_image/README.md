# Reference base images

[reference-images.json](reference-images.json) maps each case to the Docker image ID recorded when its dependencies were locked. The 64 case locks come from the December 17, 2026 pass@3 batch. A local tag such as `codingbench-base/ubuntu:24.04` can refer to different builds. The top-level keys are Docker image IDs (config digests). Registry manifest digests and Docker image IDs serve different purposes.

Build with `bash benchmark/cbrun/base_image/build.sh` from the repository root on Linux amd64 using BuildKit and the system CA bundle at `/etc/ssl/certs/ca-certificates.crt`. The build pins the Ubuntu source digest and two dated snapshots and checks the installed package inventory. Rebuilt images have new Docker IDs. The ID check below applies to historical images only. Rebuild derived images and regenerate previous supply locks with `python -m cbrun.supply lock base` from the benchmark directory.

Check the image before running a case. From this directory, supply the case ID and the local base image reference.

```bash
python3 - case054 codingbench-base/ubuntu:24.04 <<'PY'
import json
import subprocess
import sys
from pathlib import Path

case, image = sys.argv[1:]
references = json.loads(Path("reference-images.json").read_text())
expected, = [key for key, data in references.items() if case in data["cases"]]
actual = subprocess.check_output(
    ["docker", "image", "inspect", "--format", "{{.Id}}", image], text=True
).strip()
if actual != expected:
    raise SystemExit(f"{case} requires {expected}, found {actual}")
print(f"{case} matches {actual}")
PY
```

On a mismatch, use the original image verified by ID for exact replay. For a new baseline, build in a clean Docker daemon and record the base and case locks together against the same verified image. Rebuild dependent images before comparing results.

The inventory includes the case mapping for every recorded ID. For images available at extraction, it also includes the OS, architecture, creation time, uncompressed layer digests, runtime configuration, Docker build history in chronological order, Debian package versions and states, Node version, Conda packages (name, version, build, SHA-256 when recorded), and Python distributions (name, version). An entry containing only cases means the original image was unavailable for inspection.

The [Dockerfile](Dockerfile) and [build script](build.sh) describe the current build. Historical build arguments appear in the recorded layer commands. Docker history cannot recover the complete original build context, repository snapshots or installer bytes. Rebuilding today can resolve different package versions. For example, the December base build installed Python 3.12.3-1ubuntu0.18 while the case054 snapshot requires 3.12.3-1ubuntu0.17 for the development package. The manual check above detects a changed image before installation.
