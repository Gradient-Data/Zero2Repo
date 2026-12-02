# feature: F02
"""Thin transport for public constraint and value APIs."""
import json

from _helpers import assert_data_equal, build_go_driver, run_process


CONSTRAINT_DRIVER = r'''
package main

import (
    "encoding/json"
    "fmt"
    "os"
    "velnoralang.invalid/go/velnora"
    "velnoralang.invalid/go/velnora/velnoracontext"
    "velnoralang.invalid/go/velnora/errors"
    "velnoralang.invalid/go/velnora/format"
)

type request struct {
    Sources []string `json:"sources"`
    Path string `json:"path"`
    Syntax bool `json:"syntax"`
}
func diagnostic(err error) any {
    if err == nil { return nil }
    paths := [][]string{}
    positions := []map[string]any{}
    for _, e := range errors.Errors(err) { paths = append(paths, e.Path()) }
    for _, p := range errors.Positions(err) {
        positions = append(positions, map[string]any{"file":p.Filename(), "line":p.Line(), "column":p.Column()})
    }
    return map[string]any{"paths":paths, "positions":positions, "message":err.Error()}
}
func main() {
    var q request
    if err := json.NewDecoder(os.Stdin).Decode(&q); err != nil { panic(err) }
    if len(q.Sources) == 0 { panic("sources must not be empty") }
    c := velnoracontext.New()
    v := c.CompileString(q.Sources[0], velnora.Filename("source0.velnora"))
    for i, source := range q.Sources[1:] {
        w := c.CompileString(source, velnora.Filename(fmt.Sprintf("source%d.velnora", i+1)))
        v = v.Unify(w)
    }
    if q.Path != "" { v = v.LookupPath(velnora.ParsePath(q.Path)) }
    d, preferred := v.Default()
    out := map[string]any{
        "validation":diagnostic(v.Validate()),
        "concrete":diagnostic(v.Validate(velnora.Concrete(true))),
        "preferred":preferred,
    }
    b, err := v.MarshalJSON()
    out["marshal_error"] = diagnostic(err)
    if err == nil { out["value"] = json.RawMessage(b) }
    b, err = d.MarshalJSON()
    out["default_error"] = diagnostic(err)
    if err == nil { out["default_value"] = json.RawMessage(b) }
    if q.Syntax {
        b, err := format.Node(v.Syntax(velnora.Raw()))
        if err != nil { panic(err) }
        out["syntax"] = string(b)
    }
    if err := json.NewEncoder(os.Stdout).Encode(out); err != nil { panic(err) }
}
'''


def build_constraint_driver(output):
    return build_go_driver(CONSTRAINT_DRIVER, output)


def inspect_constraints(binary, *sources, path="", syntax=False, parse_float=float):
    result = run_process([binary], stdin=json.dumps({
        "sources": sources, "path": path, "syntax": syntax,
    }))
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout, parse_float=parse_float)


def assert_constraint_value(result, expected):
    assert result["validation"] is None, result
    assert result["concrete"] is None, result
    assert result["marshal_error"] is None, result
    assert_data_equal(result["value"], expected)


def assert_constraint_failure(result, path, *, incomplete=False):
    if incomplete:
        assert result["validation"] is None, result
    else:
        assert result["validation"] is not None, result
        assert path in result["validation"]["paths"], result
    for field in ("concrete", "marshal_error"):
        error = result[field]
        assert error is not None, result
        assert path in error["paths"], result
    assert "value" not in result, result
