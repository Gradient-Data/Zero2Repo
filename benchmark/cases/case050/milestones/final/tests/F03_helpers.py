# feature: F03
"""Public structural value observations, without semantic transformations."""
import json

from _helpers import build_go_driver, run_process


STRUCTURE_DRIVER = r'''
package main
import (
 "encoding/json"
 "os"
 "velnoralang.invalid/go/velnora"
 "velnoralang.invalid/go/velnora/velnoracontext"
)
func main() {
 var q struct { Sources []string; Mode string; Name string }
 if err := json.NewDecoder(os.Stdin).Decode(&q); err != nil { panic(err) }
 c := velnoracontext.New()
 v := c.CompileString(q.Sources[0])
 for _, s := range q.Sources[1:] { v = v.Unify(c.CompileString(s)) }
 out := map[string]any{}
 switch q.Mode {
 case "fields":
  it, err := v.Fields(); if err != nil { panic(err) }
  labels := []string{}
  for it.Next() { labels = append(labels, it.Selector().Unquoted()) }
  out["labels"] = labels
 case "list":
  it, err := v.List(); if err != nil { panic(err) }
  items := []json.RawMessage{}
  for it.Next() {
   b, err := it.Value().MarshalJSON(); if err != nil { panic(err) }
   items = append(items, b)
  }
  out["items"] = items
 case "lookup":
  var s velnora.Selector
  if q.Name[0] == '#' { s = velnora.Def(q.Name) } else { s = velnora.Hid(q.Name, "_") }
  w := v.LookupPath(velnora.MakePath(s))
  out["exists"] = w.Exists()
  out["valid"] = w.Validate() == nil
  out["concrete"] = w.IsConcrete()
 default: panic("unknown mode")
 }
 if err := json.NewEncoder(os.Stdout).Encode(out); err != nil { panic(err) }
}
'''


def build_structure_driver(output):
    return build_go_driver(STRUCTURE_DRIVER, output)


def inspect_structure(binary, *sources, mode="fields", name=""):
    result = run_process([binary], stdin=json.dumps({
        "Sources": sources, "Mode": mode, "Name": name,
    }))
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout)
