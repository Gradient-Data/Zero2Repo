# feature: F06
"""Package-loading transport and command output readers."""
import json
from decimal import Decimal

from _helpers import build_go_driver, candidate_cli, run_process


PACKAGE_DRIVER = r'''
package main
import (
 "encoding/json"
 "os"
 "velnoralang.invalid/go/velnora/velnoracontext"
 "velnoralang.invalid/go/velnora/load"
)
func packageError(err error) any {
 if err == nil { return nil }
 return map[string]any{"message":err.Error()}
}
func main() {
 var q struct { Dir string; Args, Tags []string }
 if err := json.NewDecoder(os.Stdin).Decode(&q); err != nil { panic(err) }
 instances := load.Instances(q.Args, &load.Config{Dir:q.Dir, Tags:q.Tags})
 out := []map[string]any{}
 ctx := velnoracontext.New()
 for _, inst := range instances {
  item := map[string]any{"load_error":packageError(inst.Err)}
  if inst.Err == nil {
   v := ctx.BuildInstance(inst)
   item["build_error"] = packageError(v.Err())
   b, err := v.MarshalJSON()
   item["marshal_error"] = packageError(err)
   if err == nil { item["value"] = json.RawMessage(b) }
  }
  out = append(out, item)
 }
 if err := json.NewEncoder(os.Stdout).Encode(out); err != nil { panic(err) }
}
'''


def build_package_driver(output):
    return build_go_driver(PACKAGE_DRIVER, output)


def inspect_packages(binary, directory, *arguments, tags=()):
    result = run_process([binary], stdin=json.dumps({
        "Dir": str(directory), "Args": list(arguments), "Tags": list(tags),
    }))
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout, parse_float=Decimal)


def write_package_files(root, files):
    for name, source in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    return root


def run_package_cli(directory, *arguments, env=None):
    return run_process([candidate_cli(), *arguments], cwd=directory, env=env)


def export_package_values(directory, *arguments, env=None):
    result = run_package_cli(directory, "export", *arguments, env=env)
    assert result.returncode == 0, result.stderr.decode()
    decoder = json.JSONDecoder(parse_float=Decimal)
    remaining = result.stdout.decode().lstrip()
    values = []
    while remaining:
        value, end = decoder.raw_decode(remaining)
        values.append(value)
        remaining = remaining[end:].lstrip()
    assert values, result
    return values


def assert_package_rejected(result):
    # A signal is not an ordinary command failure status.
    assert result.returncode > 0, result
    assert result.stderr, result


def assert_loaded_packages(observed, expected):
    assert len(observed) == len(expected), observed
    for item in observed:
        for field in ("load_error", "build_error", "marshal_error"):
            assert item[field] is None, observed
    # Package discovery order is not part of the capability.
    assert sorted(json.dumps(item["value"], sort_keys=True) for item in observed) == sorted(
        json.dumps(value, sort_keys=True) for value in expected
    ), observed
