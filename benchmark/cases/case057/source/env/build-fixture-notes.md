# Release version build/test handoff

`build-fixture.json` is the independent build selection, authored here rather
than obtained from a binary, an API, or source code. Installation validates it
and copies it and `build-product.py` to `/opt/offline/` with mode 0644. These
files survive into the source-free image and are readable by the judge user.
The manifest and recipe lock use the installed helper after the ordinary UI
build, for both the original and reference product trees. No product source
is installed or patched by this fixture.

The helper passes the selected nonempty `release_version` through Go's
`-ldflags '-X PACKAGE.Version=VALUE'` mechanism, with the package resolved
from the active tree's hidden YAML release configuration,
as supported by the original release configuration. It builds both ordinary
entry points, selected from the tree's `cmd/*/main.go` files. Go writes each
executable into the product root using its command directory name, so original
and neutral trees retain their respective public executable names. Directories
without an entry-point file are ignored; a tree with no entry points is an
error. A missing file, malformed JSON, empty token, or unexpected schema
is an error, never a request to silently omit metadata.

Later tests must independently read `/opt/offline/build-fixture.json` with
Python's JSON reader. If `release_version` is a string, assert exact equality
with GET `/api/v1/status/buildinfo`'s `data.version` in server and agent mode.
Do not infer the expected value from any product output. This file is an image
fixture, not an environment variable exported only during a build, so a fresh
pytest process sees the identical oracle. Tests must fail on a missing or
invalid fixture, rather than treat it as versionless.

To change the selected version, edit the one `release_version` field in
`source/env/build-fixture.json`, then rebuild the environment through recipe
replay. Both the linker input and the test oracle change together; neither
product source nor tests need editing.

An explicit versionless selection uses JSON null (not an empty string). From
the case directory, select it with:

```sh
python3 - <<'PY'
import json
from pathlib import Path
Path('source/env/build-fixture.json').write_text(
    json.dumps({'release_version': None}, indent=2) + '\n')
PY
```

Then rebuild the environment in the normal way. The unchanged manifest/lock
build and test entry points still apply; the helper omits `-ldflags` entirely.
The oracle explicitly says null, so later tests retain their version-string
compatibility check without asserting any supplied release value. Restore a
nonempty token and replay to return to release mode. The committed selection
is release mode; versionless mode is an explicit alternative, never a fallback.

This addition downloads nothing and changes no dependency sources or versions.
The fixture is benchmark build metadata, not a claim about an upstream release.

Dependency inventory namespaces use neutral identifiers shared by the URL map
and checksum inventory. The URL map's namespace registry stores UTF-8 code
points; installation expands them before fetching or checking modules. This
representation preserves exact public addresses, versions and integrity values,
without substituting a dependency or using a discovery service. The canonical
paths and source registration are written only into the installed image.
