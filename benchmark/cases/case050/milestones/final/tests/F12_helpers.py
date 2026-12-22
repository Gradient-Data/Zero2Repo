# feature: F12
"""Public OpenAPI and CRD API transport and standard schema observations."""
import json
from urllib.parse import unquote

from _helpers import build_go_driver, run_process
from F11_helpers import schema_validator


OPENAPI_DRIVER = r'''
package main
import (
 "encoding/json"
 "os"
 "velnoralang.invalid/go/velnora"
 "velnoralang.invalid/go/velnora/velnoracontext"
 "velnoralang.invalid/go/encoding/openapi"
 "velnoralang.invalid/go/encoding/jsonschema"
)
type probe struct { Path, Version string; Data json.RawMessage }
type request struct {
 Mode, Source string
 Document json.RawMessage
 ExpandReferences, StrictFeatures bool
 Probes []probe
}
func apiError(err error) any {
 if err == nil { return nil }; return err.Error()
}
func check(c *velnora.Context, v velnora.Value, probes []probe) []any {
 results := []any{}
 for _, p := range probes {
  w := v
  if p.Path != "" { w = w.LookupPath(velnora.ParsePath(p.Path)) }
  if !w.Exists() { panic("schema path does not exist: " + p.Path) }
  data := c.CompileBytes(p.Data)
  if err := data.Err(); err != nil { panic(err) }
  results = append(results, apiError(w.Unify(data).Validate(velnora.Concrete(true))))
 }
 return results
}
func observe(q request) map[string]any {
 c := velnoracontext.New()
 out := map[string]any{}
 cfg := &openapi.Config{Version:"3.0.0", ExpandReferences:q.ExpandReferences, StrictFeatures:q.StrictFeatures}
 switch q.Mode {
 case "extract":
  data := c.CompileBytes(q.Document)
  if err := data.Err(); err != nil { panic(err) }
  f, err := openapi.Extract(data, cfg)
  out["error"] = apiError(err)
  if err != nil { return out }
  v := c.BuildFile(f)
  out["build_error"] = apiError(v.Err())
  if v.Err() == nil { out["validation_errors"] = check(c, v, q.Probes) }
 case "generate":
  v := c.CompileString(q.Source)
  if err := v.Err(); err != nil { panic(err) }
  b, err := openapi.Gen(v, cfg)
  out["error"] = apiError(err)
  if err == nil { out["document"] = json.RawMessage(b) }
 case "crd":
  data := c.CompileBytes(q.Document)
  if err := data.Err(); err != nil { panic(err) }
  crds, err := jsonschema.ExtractCRDs(data, nil)
  out["error"] = apiError(err)
  if err != nil { return out }
  items := []any{}
  for _, crd := range crds {
   versions := map[string]any{}
   for version, f := range crd.Versions {
    v := c.BuildFile(f)
    item := map[string]any{"build_error":apiError(v.Err())}
    if v.Err() == nil {
     probes := []probe{}
     for _, p := range q.Probes { if p.Version == version { probes = append(probes, p) } }
     item["validation_errors"] = check(c, v, probes)
    }
    versions[version] = item
   }
   items = append(items, map[string]any{"data":crd.Data, "versions":versions})
  }
  out["crds"] = items
 default: panic("unknown mode")
 }
 return out
}
func main() {
 var requests []request
 if err := json.NewDecoder(os.Stdin).Decode(&requests); err != nil { panic(err) }
 outputs := []any{}
 for _, q := range requests { outputs = append(outputs, observe(q)) }
 if err := json.NewEncoder(os.Stdout).Encode(outputs); err != nil { panic(err) }
}
'''


def build_openapi_driver(output):
    return build_go_driver(OPENAPI_DRIVER, output)


def observe_openapi(binary, requests):
    result = run_process([binary], stdin=json.dumps(requests), timeout=60)
    assert result.returncode == 0, result.stderr.decode()
    outputs = json.loads(result.stdout)
    assert len(outputs) == len(requests), outputs
    return outputs


def openapi_document(schemas, version="3.0.0"):
    return {"openapi": version, "info": {"title": "Schema interoperability", "version": "1"},
            "paths": {}, "components": {"schemas": schemas}}


def component_validator(document, name, dialect="openapi"):
    # The entire document is the resolver root. The independent validator
    # resolves local references through the standard JSON Pointer carrier.
    return schema_validator(dialect, {**document, "$ref": "#/components/schemas/" + name})


def schema_references(value):
    if isinstance(value, dict):
        refs = {value["$ref"]} if "$ref" in value else set()
        for child in value.values():
            refs.update(schema_references(child))
        return refs
    if isinstance(value, list):
        refs = set()
        for child in value:
            refs.update(schema_references(child))
        return refs
    return set()


def resolve_local_pointer(document, pointer):
    assert pointer.startswith("#/"), pointer
    value = document
    for part in unquote(pointer[2:]).split("/"):
        key = part.replace("~1", "/").replace("~0", "~")
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def make_crd(group, kind, scope, schemas):
    return {"apiVersion": "apiextensions.k8s.io/v1", "kind": "CustomResourceDefinition",
            "metadata": {"name": kind.lower() + "s." + group},
            "spec": {"group": group, "scope": scope,
                     "names": {"kind": kind, "plural": kind.lower() + "s", "singular": kind.lower()},
                     "versions": [{"name": name, "schema": {"openAPIV3Schema": schema}}
                                  for name, schema in schemas.items()]}}
