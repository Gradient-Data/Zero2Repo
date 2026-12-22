# feature: F05
"""Thin observations of public value inspection and refinement APIs."""
import json

from _helpers import assert_data_equal, build_go_driver, run_process


VALUE_DRIVER = r'''
package main

import (
 "encoding/json"
 "os"
 "velnoralang.invalid/go/velnora"
 "velnoralang.invalid/go/velnora/ast"
 "velnoralang.invalid/go/velnora/velnoracontext"
 "velnoralang.invalid/go/velnora/format"
)

type request struct {
 Mode, Source, Path, Read, Other, Fill, FillPath, Attribute, Then string
 Definitions, Hidden, Optional, Final, Concrete bool
}
func failure(err error) any {
 if err == nil { return nil }
 return map[string]any{"incomplete":velnora.IsIncomplete(err), "message":err.Error()}
}
func possibleKinds(v velnora.Value) []string {
 kinds := []struct { name string; kind velnora.Kind }{
  {"null", velnora.NullKind}, {"bool", velnora.BoolKind}, {"int", velnora.IntKind},
  {"float", velnora.FloatKind}, {"string", velnora.StringKind}, {"bytes", velnora.BytesKind},
  {"struct", velnora.StructKind}, {"list", velnora.ListKind},
 }
 names := []string{}
 for _, k := range kinds {
  if v.IncompleteKind() & k.kind != velnora.BottomKind { names = append(names, k.name) }
 }
 return names
}
func state(v velnora.Value) map[string]any {
 out := map[string]any{
  "kind":v.Kind().String(), "possible":possibleKinds(v),
  "exists":v.Exists(), "is_concrete":v.IsConcrete(), "error":failure(v.Err()),
  "concrete_error":failure(v.Validate(velnora.Concrete(true))),
 }
 b, err := v.MarshalJSON()
 out["marshal_error"] = failure(err)
 if err == nil { out["data"] = json.RawMessage(b) }
 return out
}
func main() {
 var q request
 if err := json.NewDecoder(os.Stdin).Decode(&q); err != nil { panic(err) }
 c := velnoracontext.New()
 original := c.CompileString(q.Source, velnora.Filename("inspection.velnora"))
 v := original
 if q.Path != "" { v = v.LookupPath(velnora.ParsePath(q.Path)) }
 out := map[string]any{}
 switch q.Mode {
 case "state":
  out = state(v)
  if q.Read != "" {
   var value any
   var err error
   switch q.Read {
   case "null": err = v.Null()
   case "bool": value, err = v.Bool()
   case "string": value, err = v.String()
   case "bytes": value, err = v.Bytes()
   case "int64": value, err = v.Int64()
   case "uint64": value, err = v.Uint64()
   case "float64": value, err = v.Float64()
   default: panic("unknown scalar reader")
   }
   out["read_error"] = failure(err)
   out["above"] = err == velnora.ErrAbove
   out["below"] = err == velnora.ErrBelow
   if err == nil { out["value"] = value }
  }
 case "fields":
  opts := []velnora.Option{}
  if q.Definitions { opts = append(opts, velnora.Definitions(true)) }
  if q.Hidden { opts = append(opts, velnora.Hidden(true)) }
  if q.Optional { opts = append(opts, velnora.Optional(true)) }
  it, err := v.Fields(opts...)
  out["error"] = failure(err)
  if err == nil {
   fields := []map[string]any{}
   for it.Next() {
    fields = append(fields, map[string]any{
     "selector":it.Selector().String(), "selector_type":it.Selector().Type().String(),
     "field_type":it.FieldType().String(), "optional":it.IsOptional(), "value":state(it.Value()),
    })
   }
   out["fields"] = fields
  }
 case "fill":
  out["before"] = state(original)
  out["before_selection"] = state(original.LookupPath(velnora.ParsePath(q.FillPath)))
  x := c.CompileString(q.Fill)
  if err := x.Err(); err != nil { panic(err) }
  filled := original.FillPath(velnora.ParsePath(q.FillPath), x)
  out["filled"] = state(filled)
  out["selection"] = state(filled.LookupPath(velnora.ParsePath(q.FillPath)))
  if q.Then != "" {
   x := c.CompileString(q.Then)
   if err := x.Err(); err != nil { panic(err) }
   out["then"] = state(filled.FillPath(velnora.ParsePath(q.FillPath), x))
   out["original_then"] = state(original.FillPath(velnora.ParsePath(q.FillPath), x))
  }
  out["after"] = state(original)
  out["after_selection"] = state(original.LookupPath(velnora.ParsePath(q.FillPath)))
 case "equals", "subsume":
  w := c.CompileString(q.Other)
  if err := v.Err(); err != nil { panic(err) }
  if err := w.Err(); err != nil { panic(err) }
  if q.Mode == "equals" {
   out["equal"] = v.Equals(w)
   out["reverse_equal"] = w.Equals(v)
  } else {
   opts := []velnora.Option{}
   if q.Final { opts = append(opts, velnora.Final()) }
   out["error"] = failure(v.Subsume(w, opts...))
  }
 case "syntax":
  opts := []velnora.Option{velnora.Raw()}
  if q.Concrete { opts = []velnora.Option{velnora.Concrete(true)} }
  node := v.Syntax(opts...)
  b, err := format.Node(node)
  out["format_error"] = failure(err)
  if err != nil { break }
  out["source"] = string(b)
  var rebuilt velnora.Value
  switch n := node.(type) {
  case *ast.File: rebuilt = c.BuildFile(n)
  case ast.Expr: rebuilt = c.BuildExpr(n)
  default: panic("unexpected syntax node")
  }
  out["rebuilt"] = state(rebuilt)
 case "metadata":
  docs := []string{}
  for _, group := range v.Doc() { docs = append(docs, group.Text()) }
  out["docs"] = docs
  p := v.Pos()
  out["position"] = map[string]any{"valid":p.IsValid(), "file":p.Filename(), "line":p.Line(), "column":p.Column()}
  if q.Attribute != "" {
   a := v.Attribute(q.Attribute)
   out["attribute_error"] = failure(a.Err())
   if a.Err() == nil {
    out["attribute_name"] = a.Name()
    arg, err := a.String(0)
    out["argument_error"] = failure(err)
    if err == nil { out["argument"] = arg }
    value, found, err := a.Lookup(1, "unit")
    out["lookup_error"] = failure(err)
    out["found"] = found
    if err == nil && found { out["unit"] = value }
   }
  }
  root, path := v.ReferencePath()
  out["reference_exists"] = root.Exists()
  out["reference_path"] = path.String()
  if root.Exists() {
   out["reference_root"] = state(root)
   out["reference_target"] = state(root.LookupPath(path))
  }
  out["value"] = state(v)
 default: panic("unknown mode")
 }
 if err := json.NewEncoder(os.Stdout).Encode(out); err != nil { panic(err) }
}
'''


def build_value_driver(output):
    return build_go_driver(VALUE_DRIVER, output)


def inspect_value(binary, source, *, mode="state", **options):
    result = run_process([binary], stdin=json.dumps({
        "Mode": mode, "Source": source, **options,
    }))
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout)


def assert_inspected_data(state, expected):
    assert state["error"] is None, state
    assert state["concrete_error"] is None, state
    assert state["marshal_error"] is None, state
    assert state["exists"] is True, state
    assert_data_equal(state["data"], expected)


def assert_inspected_failure(state, *, incomplete):
    for key in ("concrete_error", "marshal_error"):
        assert state[key] is not None, state
        assert state[key]["incomplete"] is incomplete, state
    if not incomplete:
        assert state["error"] is not None, state
        assert state["error"]["incomplete"] is False, state
    assert "data" not in state, state


def assert_preserved_inspection(before, after):
    """Compare semantic observations, excluding diagnostic prose."""
    assert set(before["possible"]) == set(after["possible"]), (before, after)
    for key in ("kind", "exists", "is_concrete"):
        assert before[key] == after[key], (before, after)
    for key in ("error", "concrete_error", "marshal_error"):
        assert (before[key] is None) == (after[key] is None), (before, after)
        if before[key] is not None:
            assert before[key]["incomplete"] == after[key]["incomplete"], (before, after)
    assert ("data" in before) == ("data" in after), (before, after)
    if "data" in before:
        assert before["data"] == after["data"], (before, after)
