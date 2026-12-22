# feature: F00
"""Shared process and structured-result utilities for the velunex suite."""

import json
import os
import subprocess
import tempfile
from pathlib import Path
from collections.abc import Mapping


def run_process(command, *, input_text=None, timeout=30, env=None):
    """Return a completed process with stdout, stderr and its actual exit status.

    The child runs in the current product directory. ``env``, when supplied,
    overrides individual inherited environment variables. Launch and timeout
    errors propagate; a nonzero exit status is returned rather than concealed.
    """
    child_env = os.environ.copy()
    if env is not None:
        child_env.update(env)
    return subprocess.run(
        command, input=input_text, text=True, capture_output=True,
        timeout=timeout, env=child_env, check=False,
    )


def run_json(command, *, input_value=None, timeout=30, env=None):
    """Return the JSON value emitted on stdout by a command.

    The input value is sent as JSON on stdin. Nonzero exit raises
    CalledProcessError with both output channels; launch, timeout, encoding and
    JSON parsing errors propagate. The child uses the product directory.
    """
    result = run_process(command, input_text=json.dumps(input_value),
                         timeout=timeout, env=env)
    result.check_returncode()
    return json.loads(result.stdout)


def run_javascript(command, source, *, input_value=None, timeout=30, env=None):
    """Read a probe-owned observation separately from library console output.

    The caller emits its serialized observation with ``emitObservation``. The
    temporary file belongs to this probe, so product diagnostics on stdout do
    not become an undocumented library-silence requirement. Process failures,
    timeouts, missing observations and malformed JSON still raise.
    """
    with tempfile.TemporaryDirectory(prefix="graph-observation-") as directory:
        observation = Path(directory) / "result.json"
        preamble = ("const emitObservation = value => require('node:fs').writeFileSync("
                    + json.dumps(str(observation)) + ", value);\n")
        result = run_process([*command, "-e", preamble + source],
                             input_text=json.dumps(input_value), timeout=timeout, env=env)
        try:
            result.check_returncode()
        except subprocess.CalledProcessError as error:
            error.add_note("JavaScript probe stderr:\n" + result.stderr)
            raise
        return json.loads(observation.read_text())


def build_subgraph(command, source, *, input_value=None, timeout=30, env=None):
    """Return JSON from a caller-supplied subgraph-building script.

    The script selects public entry points and serializes the observations it
    needs. Nonzero status and process or JSON errors raise.
    """
    return run_javascript(command, source, input_value=input_value,
                          timeout=timeout, env=env)


def compose_services(command, source, *, input_value=None, timeout=30, env=None):
    """Return JSON from a caller-supplied composition script.

    The script selects public entry points and serializes its observations.
    Nonzero status and process or JSON errors raise.
    """
    return run_javascript(command, source, input_value=input_value,
                          timeout=timeout, env=env)


def build_query_plan(command, source, *, input_value=None, timeout=30, env=None):
    """Return JSON from a caller-supplied query-planning script.

    The script selects public entry points and serializes its observations.
    Nonzero status and process or JSON errors raise.
    """
    return run_javascript(command, source, input_value=input_value,
                          timeout=timeout, env=env)


def start_gateway(command, source, *, input_value=None, timeout=30, env=None):
    """Return JSON from a caller-supplied gateway lifecycle script.

    The script performs and awaits loading, execution, updates and cleanup in
    the same child as needed. Nonzero status and process or JSON errors raise.
    """
    return run_javascript(command, source, input_value=input_value,
                          timeout=timeout, env=env)


def data_source_probe(command, source, *, input_value=None, timeout=30, env=None):
    """Return JSON observations from a caller-supplied data-source script.

    The script controls recording and cleanup. Nonzero status and process or
    JSON errors raise; missing observations are not substituted for failures.
    """
    return run_javascript(command, source, input_value=input_value,
                          timeout=timeout, env=env)


def walk_json(value):
    """Yield each JSON value recursively, including the root and container values.

    Mapping values and list elements are visited in their existing order. This
    function starts no process; errors raised while iterating propagate.
    """
    yield value
    if isinstance(value, Mapping):
        for child in value.values():
            yield from walk_json(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_json(child)


def plan_nodes(plan, kind):
    """Return all objects in a JSON plan whose explicit kind equals ``kind``.

    This function starts no process and does not validate plan semantics;
    traversal errors propagate.
    """
    return [node for node in walk_json(plan)
            if isinstance(node, Mapping) and node.get("kind") == kind]
