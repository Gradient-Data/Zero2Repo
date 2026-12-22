# feature: F14
"""Thin transports for public Go interoperability and generated VELNORA packages."""
import json

from _helpers import build_go_driver, run_process
from F06_helpers import run_package_cli, write_package_files
from F09_helpers import conversion_success


GO_INTEROP_DRIVER = r'''
package main
import (
 "encoding/json"
 "os"
 "reflect"
 "velnoralang.invalid/go/velnora"
 "velnoralang.invalid/go/velnora/velnoracontext"
 "velnoralang.invalid/go/velnora/load"
 "velnoralang.invalid/go/velnora/ast"
 "velnoralang.invalid/go/velnora/parser"
 "velnoralang.invalid/go/velnorago"
)
type InteropRecord struct {
 Name string `json:"name"`
 Items []int `json:"items"`
 Nested map[string][]bool `json:"nested"`
}
type InteropSum struct {
 A int `velnora:"C-B" json:",omitempty"`
 B int `velnora:"C-A" json:",omitempty"`
 C int `velnora:"A+B & >=5" json:",omitempty"`
}
type InteropZero struct {
 A int `velnora:"C-B" json:",omitzero"`
 B int `velnora:"C-A" json:",omitzero"`
 C int `velnora:"A+B" json:",omitzero"`
}
type InteropPointers struct {
 A *int `velnora:"C-B"`
 B *int `velnora:"C-A"`
 C *int `velnora:"A+B"`
}
type InteropPlain struct { A, B, C int }
func interopError(err error) any {
 if err == nil { return nil }; return err.Error()
}
func interopTarget(name string) any {
 switch name {
 case "bool": return new(bool)
 case "string": return new(string)
 case "bytes": return new([]byte)
 case "bytearray": return new([3]byte)
 case "int": return new(int)
 case "int8": return new(int8)
 case "int16": return new(int16)
 case "int32": return new(int32)
 case "int64": return new(int64)
 case "uint": return new(uint)
 case "uint8": return new(uint8)
 case "uint16": return new(uint16)
 case "uint32": return new(uint32)
 case "uint64": return new(uint64)
 case "uintptr": return new(uintptr)
 case "float32": return new(float32)
 case "float64": return new(float64)
 case "array": return new([3]int)
 case "slice": return new([]int)
 case "map": return new(map[string]int)
 case "record": return new(InteropRecord)
 case "pointer": return new(*int)
 case "sum": return new(InteropSum)
 case "zero": return new(InteropZero)
 case "pointers": return new(InteropPointers)
 case "plain": return new(InteropPlain)
 default: panic("unknown Go input type")
 }
}
func main() {
 var q struct {
  Mode, Type, Source, Constraint, Dir, File string
  Data json.RawMessage
  Probes []struct { Path, Data string }
  Reads []string
 }
 if err := json.NewDecoder(os.Stdin).Decode(&q); err != nil { panic(err) }
 out := map[string]any{}
 ctx := velnoracontext.New()
 switch q.Mode {
 case "package":
  instances := load.Instances([]string{"."}, &load.Config{Dir:q.Dir})
  if len(instances) != 1 { panic("expected one generated package") }
  if instances[0].Err != nil { panic(instances[0].Err) }
  v := ctx.BuildInstance(instances[0])
  if v.Err() != nil { panic(v.Err()) }
  checks := []any{}
  for _, p := range q.Probes {
   schema := v.LookupPath(velnora.ParsePath(p.Path))
   if !schema.Exists() { panic("requested generated definition is missing") }
   data := ctx.CompileString(p.Data)
   if data.Err() != nil { panic(data.Err()) }
   checks = append(checks, interopError(schema.Unify(data).Validate(velnora.Concrete(true))))
  }
  out["checks"] = checks
  values := []any{}
  for _, path := range q.Reads {
   b, err := v.LookupPath(velnora.ParsePath(path)).MarshalJSON()
   if err != nil { panic(err) }; values = append(values, json.RawMessage(b))
  }
  out["values"] = values
  if q.File != "" {
   f, err := parser.ParseFile(q.File, nil)
   if err != nil { panic(err) }
   names := []string{}
   for _, decl := range f.Decls {
    if field, ok := decl.(*ast.Field); ok {
     name, _, err := ast.LabelName(field.Label)
     if err != nil { panic(err) }; names = append(names, name)
    }
   }
   out["declarations"] = names
  }
 case "validate", "complete":
  target := interopTarget(q.Type)
  if err := json.Unmarshal(q.Data, target); err != nil { panic(err) }
  c := &velnorago.Context{}
  var err error
  if q.Constraint != "" { err = c.Constrain(target, q.Constraint) }
  out["association_error"] = interopError(err)
  if err == nil {
   if q.Mode == "validate" { err = c.Validate(target) } else { err = c.Complete(target) }
   out["error"] = interopError(err)
  }
  out["value"] = target
 case "decode":
  v := ctx.CompileString(q.Source)
  if v.Err() != nil { panic(v.Err()) }
  target := interopTarget(q.Type)
  if q.Constraint == "nonpointer" { target = reflect.ValueOf(target).Elem().Interface() }
  err := v.Decode(target)
  out["error"] = interopError(err)
  if err == nil { out["value"] = target }
 case "encode", "type":
  var input any
  switch q.Type {
  case "channel": input = make(chan int)
  case "function": input = func(){}
  case "complex": input = complex(2, 3)
  default:
   target := interopTarget(q.Type)
   if q.Mode == "encode" {
    if err := json.Unmarshal(q.Data, target); err != nil { panic(err) }
   }
   input = reflect.ValueOf(target).Elem().Interface()
  }
  var v velnora.Value
  if q.Mode == "type" { v = ctx.EncodeType(input) } else { v = ctx.Encode(input) }
  out["error"] = interopError(v.Err())
  if v.Err() == nil {
   if q.Mode == "type" {
    checks := []any{}
    for _, p := range q.Probes {
     data := ctx.CompileString(p.Data)
     if data.Err() != nil { panic(data.Err()) }
     checks = append(checks, interopError(v.Unify(data).Validate(velnora.Concrete(true))))
    }
    out["checks"] = checks
   } else {
    out["kind"] = v.Kind().String()
    if v.Kind() == velnora.BytesKind {
     b, err := v.Bytes(); if err != nil { panic(err) }; out["bytes"] = b
    } else {
     b, err := v.MarshalJSON(); if err != nil { panic(err) }; out["value"] = json.RawMessage(b)
    }
   }
  }
 default: panic("unknown operation")
 }
 if err := json.NewEncoder(os.Stdout).Encode(out); err != nil { panic(err) }
}
'''


def build_interop_driver(output):
    return build_go_driver(GO_INTEROP_DRIVER, output)


def observe_interop(binary, mode, type="", *, data=None, source="", constraint="",
                    directory=None, file=None, probes=(), reads=()):
    result = run_process([binary], stdin=json.dumps({
        "Mode": mode, "Type": type, "Data": data, "Source": source,
        "Constraint": constraint, "Dir": str(directory or ""), "File": str(file or ""),
        "Probes": [{"Path": path, "Data": value} for path, value in probes], "Reads": list(reads),
    }))
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout)


def make_go_source_module(root, files):
    return write_package_files(root, {
        "go.mod": "module interop.test\n\ngo 1.26.0\n",
        "velnora.mod/module.velnora": 'module: "interop.test"\nlanguage: version: "v0.17.0"\n',
        **files,
    })


def generate_go_schema(root, package, *, codec=None, omit=(), outfile=None):
    options = ["--local"] if outfile is None else ["--outfile", str(outfile)]
    if codec is not None:
        options += ["--codec", codec]
    for selector in omit:
        options += ["--omit", selector]
    conversion_success(run_package_cli(root, "get", "go", *options, package))


def assert_go_schema(binary, directory, probes, *, file=None, reads=(), expected_values=()):
    observed = observe_interop(binary, "package", directory=directory, file=file,
                              probes=[(path, json.dumps(data)) for path, data, _ in probes], reads=reads)
    assert [error is None for error in observed["checks"]] == [ok for _, _, ok in probes], observed
    assert observed["values"] == list(expected_values), observed
    return observed
