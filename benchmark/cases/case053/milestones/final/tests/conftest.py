# feature: F00
"""Build the current product CLI once, independently of candidate installation."""

import os
import shutil

import pytest

from _helpers import run_command


@pytest.fixture(scope="session", autouse=True)
def product_cli(tmp_path_factory):
    """Supply every CLI caller, including direct subprocess calls, via scoped PATH.

    The harness starts pytest in the read-only product module. Only the binary
    and build cache go in test-owned temporary storage; provisioned dependencies
    are read offline. Build and startup failures remain prerequisite errors.
    """
    directory = tmp_path_factory.mktemp("product-cli")
    executable = directory / "velqora"
    go = shutil.which("go")
    assert go is not None, "provisioned Go executable is missing from PATH"
    result = run_command(
        [go, "build", "-buildvcs=false", "-o", str(executable),
         "./cmd/velqora"],
        env={"GOPROXY": "off", "GOSUMDB": "off", "GOTOOLCHAIN": "local",
             "GOCACHE": str(directory / "go-cache")},
        timeout=180,
    )
    assert result.returncode == 0, (
        f"CLI build failed ({result.returncode}): {result.args!r}\n"
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    assert executable.is_file() and os.access(executable, os.X_OK), (
        f"CLI build did not create an executable: {executable}\n"
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("PATH", str(directory) + os.pathsep + os.environ.get("PATH", ""))
        yield executable
