# feature: F17
"""Public syntax observations for consolidation and trimming."""
import json

from _helpers import ProcessExecutionError, build_go_driver, run_process
from F09_helpers import conversion_success


TRANSFORM_READER = r'''
package main
import (
 "encoding/json"
 "os"
 "strconv"
 "velnoralang.invalid/go/velnora/ast"
 "velnoralang.invalid/go/velnora/parser"
)
func main() {
 var source string
 if err := json.NewDecoder(os.Stdin).Decode(&source); err != nil { panic(err) }
 f, err := parser.ParseFile("result.velnora", source)
 if err != nil { panic(err) }
 imports := []string{}
 for _, decl := range f.Decls {
  declaration, ok := decl.(*ast.ImportDecl)
  if !ok { continue }
  for _, spec := range declaration.Specs {
   name, err := strconv.Unquote(spec.Path.Value)
   if err != nil { panic(err) }
   imports = append(imports, name)
  }
 }
 fields := [][]string{}
 var walk func(ast.Node, []string)
 walk = func(node ast.Node, prefix []string) {
  ast.Walk(node, func(n ast.Node) bool {
   field, ok := n.(*ast.Field)
   if !ok { return true }
   label, _, err := ast.LabelName(field.Label)
   // Pattern and computed labels are not concrete field declarations.
   if err != nil { return false }
   path := append(append([]string{}, prefix...), label)
   fields = append(fields, path)
   walk(field.Value, path)
   return false
  }, nil)
 }
 walk(f, nil)
 if err := json.NewEncoder(os.Stdout).Encode(map[string]any{
  "imports":imports, "fields":fields,
 }); err != nil { panic(err) }
}
'''


def build_transform_reader(output):
    try:
        return build_go_driver(TRANSFORM_READER, output)
    except ProcessExecutionError as error:
        raise AssertionError(error.stderr.decode()) from error


def read_transform_syntax(reader, source):
    result = run_process([reader], stdin=json.dumps(source))
    return json.loads(conversion_success(result))
