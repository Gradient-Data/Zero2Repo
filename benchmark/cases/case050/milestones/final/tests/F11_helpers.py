# feature: F11
"""Thin JSON transport for the public JSON Schema extraction/generation APIs."""
import json
import os
from pathlib import Path
import sys

from _helpers import build_go_driver, run_process

# Ship pinned independent validators with the feature so judging needs no
# network or image mutation. The archive retains upstream licenses/metadata
# and F11_PROVENANCE.json records the original wheel checksums.
sys.path.insert(0, str(Path(__file__).with_name("F11_oracle.zip")))
os.environ["PYRSISTENT_NO_C_EXTENSION"] = "1"
from jsonschema import (Draft4Validator, Draft6Validator, Draft7Validator,
                        Draft201909Validator, Draft202012Validator)
from openapi_schema_validator import OAS30Validator


def schema_validator(draft, schema):
    validators = {
        "http://json-schema.org/draft-04/schema#": Draft4Validator,
        "http://json-schema.org/draft-06/schema#": Draft6Validator,
        "http://json-schema.org/draft-07/schema#": Draft7Validator,
        "https://json-schema.org/draft/2019-09/schema": Draft201909Validator,
        "https://json-schema.org/draft/2020-12/schema": Draft202012Validator,
        "openapi": OAS30Validator,
    }
    validator = validators[draft]
    # The OAS 3.0 validator uses a draft-4 meta-schema that cannot describe
    # nullable without type; actual instance validation follows OAS 3.0.
    if draft != "openapi":
        validator.check_schema(schema)
    return validator(schema)


JSONSCHEMA_DRIVER = r'''
package main
import (
 "encoding/json"
 "fmt"
 "os"
 "velnoralang.invalid/go/velnora"
 "velnoralang.invalid/go/velnora/ast"
 "velnoralang.invalid/go/velnora/velnoracontext"
 "velnoralang.invalid/go/encoding/jsonschema"
)
type probe struct { Path string; Data json.RawMessage }
type request struct {
 Mode string
 Schema json.RawMessage
 Source string
 Paths []string
 Version string
 Root string
 SingleRoot bool
 Roots []string
 Mapping map[string]string
 Strict, StrictKeywords, StrictFeatures, ExplicitOpen bool
 Probes []probe
}
func errorValue(err error) any {
 if err == nil { return nil }; return err.Error()
}
func version(s string) jsonschema.Version {
 if s == "" { return jsonschema.VersionUnknown }
 if s == "openapi" { return jsonschema.VersionOpenAPI }
 v, err := jsonschema.ParseVersion(s); if err != nil { panic(err) }; return v
}
func observe(q request) map[string]any {
 c := velnoracontext.New()
 out := map[string]any{}
 switch q.Mode {
 case "extract":
  data := c.CompileBytes(q.Schema)
  if err := data.Err(); err != nil { panic(err) }
  cfg := &jsonschema.Config{Root:q.Root, SingleRoot:q.SingleRoot, Roots:q.Roots,
   DefaultVersion:version(q.Version), Strict:q.Strict,
   StrictKeywords:q.StrictKeywords, StrictFeatures:q.StrictFeatures}
  if q.Mapping != nil {
   cfg.MapRef = func(loc jsonschema.SchemaLoc) (string, velnora.Path, error) {
    p, ok := q.Mapping[loc.Path.String()]
    if !loc.IsLocal || !ok { return "", velnora.Path{}, fmt.Errorf("unmapped schema location: %v", loc) }
    return "", velnora.ParsePath(p), nil
   }
  }
  f, err := jsonschema.Extract(data, cfg)
  out["error"] = errorValue(err)
  if err != nil { return out }
  v := c.BuildFile(f)
  out["build_error"] = errorValue(v.Err())
  if v.Err() != nil { return out }
  results := []any{}
  for _, p := range q.Probes {
   w := v
   if p.Path != "" { w = w.LookupPath(velnora.ParsePath(p.Path)) }
   if !w.Exists() { panic("extracted schema path does not exist: " + p.Path) }
   instance := c.CompileBytes(p.Data)
   if err := instance.Err(); err != nil { panic(err) }
   results = append(results, errorValue(w.Unify(instance).Validate(velnora.Concrete(true))))
  }
  out["validation_errors"] = results
 case "generate", "many":
  root := c.CompileString(q.Source)
  if err := root.Err(); err != nil { panic(err) }
  values := []velnora.Value{}
  for _, p := range q.Paths {
   v := root
   if p != "" { v = root.LookupPath(velnora.ParsePath(p)) }
   if !v.Exists() { panic("source path does not exist: " + p) }
   values = append(values, v)
  }
  marshal := func(e ast.Expr) json.RawMessage {
   b, err := c.BuildExpr(e).MarshalJSON(); if err != nil { panic(err) }; return b
  }
  cfg := &jsonschema.GenerateConfig{Version:version(q.Version), ExplicitOpen:q.ExplicitOpen}
  if q.Mode == "generate" {
   e, err := jsonschema.Generate(values[0], cfg)
   out["error"] = errorValue(err)
   if err == nil { out["schema"] = marshal(e) }
  } else {
   exprs, defs, err := jsonschema.GenerateMany(values, "#/$defs", cfg)
   out["error"] = errorValue(err)
   if err != nil { return out }
   schemas := []json.RawMessage{}
   for _, e := range exprs { schemas = append(schemas, marshal(e)) }
   shared := map[string]json.RawMessage{}
   for name, e := range defs { shared[name] = marshal(e) }
   out["schemas"] = schemas; out["definitions"] = shared
  }
 default: panic("unknown mode")
 }
 return out
}
func main() {
 var requests []request
 if err := json.NewDecoder(os.Stdin).Decode(&requests); err != nil { panic(err) }
 results := []any{}
 for _, q := range requests { results = append(results, observe(q)) }
 if err := json.NewEncoder(os.Stdout).Encode(results); err != nil { panic(err) }
}
'''


def build_jsonschema_driver(output):
    return build_go_driver(JSONSCHEMA_DRIVER, output)


def observe_jsonschemas(binary, requests):
    result = run_process([binary], stdin=json.dumps(requests, ensure_ascii=False), timeout=60)
    assert result.returncode == 0, result.stderr.decode()
    outputs = json.loads(result.stdout)
    assert len(outputs) == len(requests), outputs
    return outputs


def assert_extracted_acceptance(result, expected):
    assert result["error"] is None, result
    assert result["build_error"] is None, result
    errors = result["validation_errors"]
    assert len(errors) == len(expected), result
    assert [error is None for error in errors] == expected, result


def extraction_request(schema, instances, *, path="", **config):
    return {"Mode": "extract", "Schema": schema,
            "Probes": [{"Path": path, "Data": data} for data in instances], **config}
