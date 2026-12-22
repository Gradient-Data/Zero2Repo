# feature: F04
"""Additional public observations for generated and unresolved values."""
import json

from _helpers import build_go_driver, run_process


REFERENCE_DRIVER = r'''
package main
import (
 "encoding/json"
 "os"
 "velnoralang.invalid/go/velnora"
 "velnoralang.invalid/go/velnora/velnoracontext"
)
func main() {
 var q struct { Sources []string; Path string; Kind string }
 if err := json.NewDecoder(os.Stdin).Decode(&q); err != nil { panic(err) }
 c := velnoracontext.New()
 v := c.CompileString(q.Sources[0])
 for _, s := range q.Sources[1:] { v = v.Unify(c.CompileString(s)) }
 if q.Path != "" { v = v.LookupPath(velnora.ParsePath(q.Path)) }
 err := v.Validate(velnora.Concrete(true))
 out := map[string]any{"failed":err != nil, "incomplete":velnora.IsIncomplete(err)}
 if q.Kind != "" {
  var value any
  switch q.Kind {
  case "string": value, err = v.String()
  case "bytes": value, err = v.Bytes()
  default: panic("unknown kind")
  }
  out["read_failed"] = err != nil
  out["read_incomplete"] = velnora.IsIncomplete(err)
  if err == nil { out["value"] = value }
 }
 if err := json.NewEncoder(os.Stdout).Encode(out); err != nil { panic(err) }
}
'''


def build_reference_driver(output):
    return build_go_driver(REFERENCE_DRIVER, output)


def inspect_reference(binary, *sources, path="", kind=""):
    result = run_process([binary], stdin=json.dumps({
        "Sources": sources, "Path": path, "Kind": kind,
    }))
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout)
