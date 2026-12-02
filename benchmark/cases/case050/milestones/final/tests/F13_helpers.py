# feature: F13
"""Protobuf public API transport and an independent message format reader."""
import json
import os
import tempfile
from pathlib import Path

from _helpers import build_go_driver, run_process


PROTOBUF_DRIVER = r'''
package main
import (
 "encoding/json"
 "os"
 "velnoralang.invalid/go/velnora"
 "velnoralang.invalid/go/velnora/velnoracontext"
 "velnoralang.invalid/go/encoding/protobuf"
)
func errorValue(err error) any {
 if err == nil { return nil }; return err.Error()
}
func main() {
 var q struct {
  Root, File, Source, EnumMode, Package string
  Extract, Concrete bool
  ReadPaths []string
  Probes []struct { Path, Data string }
 }
 if err := json.NewDecoder(os.Stdin).Decode(&q); err != nil { panic(err) }
 config := &protobuf.Config{Root:q.Root, Paths:[]string{q.Root}, EnumMode:q.EnumMode}
 ctx := velnoracontext.New()
 var v velnora.Value
 var err error
 out := map[string]any{}
 if q.Extract {
  f, e := protobuf.Extract(q.File, q.Source, config)
  err = e
  if err == nil { v = ctx.BuildFile(f) }
 } else {
  ex := protobuf.NewExtractor(config)
  err = ex.AddFile(q.File, nil)
  if err == nil {
   instances, e := ex.Instances(); err = e
   if err == nil {
    found := false
    for _, inst := range instances {
     if inst.ImportPath == q.Package {
      v = ctx.BuildInstance(inst); found = true; break
     }
    }
    if !found { panic("requested generated package is missing") }
   }
  }
 }
 out["import_error"] = errorValue(err)
 if err == nil {
  out["build_error"] = errorValue(v.Err())
  checks := []map[string]any{}
  for _, p := range q.Probes {
   schema := v.LookupPath(velnora.ParsePath(p.Path))
   if !schema.Exists() { panic("requested message definition is missing") }
   data := ctx.CompileString(p.Data)
   if e := data.Err(); e != nil { panic(e) }
   checks = append(checks, map[string]any{"error":errorValue(schema.Unify(data).Validate(velnora.Concrete(q.Concrete)))})
  }
  out["checks"] = checks
  values := []map[string]any{}
  for _, path := range q.ReadPaths {
   selected := v.LookupPath(velnora.ParsePath(path))
   b, e := selected.MarshalJSON()
   item := map[string]any{"error":errorValue(e)}
   if e == nil { item["value"] = json.RawMessage(b) }
   values = append(values, item)
  }
  out["values"] = values
 }
 if err := json.NewEncoder(os.Stdout).Encode(out); err != nil { panic(err) }
}
'''


# This binary imports only the independent Protobuf compiler/runtime, in its
# own module so a product's replacements cannot substitute its interpretation.
MESSAGE_READER = r'''
package main
import (
 "context"
 "encoding/json"
 "os"
 "github.com/bufbuild/protocompile"
 "google.golang.org/protobuf/encoding/protojson"
 "google.golang.org/protobuf/encoding/prototext"
 "google.golang.org/protobuf/reflect/protoreflect"
 "google.golang.org/protobuf/types/dynamicpb"
)
func main() {
 var q struct { Source, Message, Format, Data string }
 if err := json.NewDecoder(os.Stdin).Decode(&q); err != nil { panic(err) }
 compiler := protocompile.Compiler{Resolver:&protocompile.SourceResolver{
  Accessor:protocompile.SourceAccessorFromMap(map[string]string{"input.proto":q.Source}),
 }}
 files, err := compiler.Compile(context.Background(), "input.proto")
 if err != nil { panic(err) }
 descriptor := files[0].Messages().ByName(protoreflect.Name(q.Message))
 if descriptor == nil { panic("message not found") }
 msg := dynamicpb.NewMessage(descriptor)
 switch q.Format {
 case "json": err = protojson.Unmarshal([]byte(q.Data), msg)
 case "textproto": err = prototext.Unmarshal([]byte(q.Data), msg)
 default: panic("unsupported format")
 }
 if err != nil { panic(err) }
 b, err := protojson.Marshal(msg)
 if err != nil { panic(err) }
 if _, err := os.Stdout.Write(b); err != nil { panic(err) }
}
'''


def build_protobuf_driver(output):
    return build_go_driver(PROTOBUF_DRIVER, output)


def observe_protobuf(
    binary, root, *, source=None, file="main.proto", package="", enum_mode="",
    probes=(), concrete=True, read_paths=(),
):
    result = run_process([binary], stdin=json.dumps({
        "Root": str(root), "File": file, "Source": "" if source is None else source,
        "Extract": source is not None, "Concrete": concrete, "Package": package, "EnumMode": enum_mode,
        "Probes": [{"Path": path, "Data": data} for path, data in probes],
        "ReadPaths": list(read_paths),
    }))
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout)


def assert_proto_acceptance(observed, expected):
    assert observed["import_error"] is None, observed
    assert observed["build_error"] is None, observed
    assert [item["error"] is None for item in observed["checks"]] == expected, observed


def build_message_reader(output):
    with tempfile.TemporaryDirectory(prefix="f13-independent-protobuf-") as directory:
        root = Path(directory)
        (root / "go.mod").write_text(
            "module acceptance.invalid/protobuf-reader\n\ngo 1.26.0\n\nrequire (\n"
            "github.com/bufbuild/protocompile v0.14.2-0.20260824170637-a01cc8856977\n"
            "google.golang.org/protobuf v1.36.12\n"
            "golang.org/x/sync v0.24.0\n)\n", encoding="utf-8")
        environment = dict(os.environ, GOPROXY="off", GOSUMDB="off", GOFLAGS="-mod=mod")
        return build_go_driver(MESSAGE_READER, output, cwd=root, env=environment)


def read_protobuf_message(binary, source, data, format):
    result = run_process([binary], stdin=json.dumps({
        "Source": source, "Message": "Packet", "Format": format,
        "Data": data.decode() if isinstance(data, bytes) else data,
    }))
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout)
