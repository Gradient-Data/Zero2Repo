# feature: F16
"""Source formatting and public syntax observations."""
import json
import re

from _helpers import build_go_driver, candidate_cli, run_process
from F09_helpers import conversion_success


FORMAT_DRIVER = r'''
package main
import (
 "encoding/json"
 "os"
 "velnoralang.invalid/go/velnora/ast"
 "velnoralang.invalid/go/velnora/format"
 "velnoralang.invalid/go/velnora/parser"
)
func main() {
 var q struct { Mode, Source string }
 if err := json.NewDecoder(os.Stdin).Decode(&q); err != nil { panic(err) }
 out := map[string]any{}
 if q.Mode == "format" {
  b, err := format.Source([]byte(q.Source))
  out["error"] = err != nil
  if err == nil { out["source"] = string(b) }
 } else if q.Mode == "inspect" {
  f, err := parser.ParseFile("formatted.velnora", q.Source, parser.ParseComments)
  if err != nil { panic(err) }
  fields := map[string][]string{}
  for _, decl := range f.Decls {
   field, ok := decl.(*ast.Field); if !ok { continue }
   label, _, err := ast.LabelName(field.Label); if err != nil { panic(err) }
   comments := []string{}
   ast.Walk(field, func(n ast.Node) bool {
    for _, group := range ast.Comments(n) { comments = append(comments, group.Text()) }
    return true
   }, nil)
   fields[label] = comments
  }
  out["fields"] = fields
 } else { panic("unknown mode") }
 if err := json.NewEncoder(os.Stdout).Encode(out); err != nil { panic(err) }
}
'''


def build_format_driver(output):
    return build_go_driver(FORMAT_DRIVER, output)


def observe_format_api(driver, source, *, mode="format"):
    result = run_process([driver], stdin=json.dumps({"Mode": mode, "Source": source}))
    return json.loads(conversion_success(result))


def formatted_api_source(driver, source):
    observed = observe_format_api(driver, source)
    assert observed["error"] is False, observed
    return observed["source"]


def formatted_stdin(directory, source):
    result = run_process([candidate_cli(), "fmt", "-"], cwd=directory, stdin=source)
    return conversion_success(result).decode()


def apply_format_diff(directory, original, difference):
    """Apply the public unified diff with an independent format reader."""
    assert difference, "Expected an actual formatting difference"
    before = directory / "before.velnora"
    delta = directory / "format.diff"
    after = directory / "after.velnora"
    before.write_text(original, encoding="utf-8")
    delta.write_bytes(difference)
    result = run_process([
        "patch", "--batch", "--fuzz=0", "--output", after, before, delta,
    ], cwd=directory)
    assert result.returncode == 0, (result.stdout, result.stderr, difference)
    return after.read_text(encoding="utf-8")


def source_field_comments(source):
    """Observe comment anchors in source, independently of AST attachment.

    Only top-level declarations are selected. Quoted/raw/multiline contents
    are tokens, so comment markers or labels inside literals are not anchors.
    """
    token = re.compile(r'''(?P<comment>//[^\n]*|/\*[\s\S]*?\*/)|(?P<literal>\#*(?:"""[\s\S]*?"""|'{3}[\s\S]*?'{3}|"(?:\\[\s\S]|[^"\\])*"|'(?:\\[\s\S]|[^'\\])*')\#*)|(?P<label>\#?[A-Za-z_][A-Za-z_0-9]*[?!]?\s*:)|(?P<bracket>[{}\[\]()])''')
    fields, pending = {}, []
    current, depth, last_code_line = None, 0, None
    cursor = 0
    for match in token.finditer(source):
        between = source[cursor:match.start()]
        if between.strip():
            last_code_line = source.count("\n", 0, cursor + len(between.rstrip()))
        line = source.count("\n", 0, match.start())
        kind, text = match.lastgroup, match.group()
        if kind == "comment":
            comment = text[2:-2] if text.startswith("/*") else text[2:]
            lines = [part.strip().lstrip("*").strip() for part in comment.splitlines()]
            if current is not None and (depth or last_code_line == line):
                fields[current].extend(lines)
            else:
                pending.extend(lines)
        elif kind == "label" and depth == 0:
            current = text.split(":", 1)[0].strip().rstrip("?!")
            fields.setdefault(current, []).extend(pending)
            pending = []
            last_code_line = line
        else:
            if kind == "bracket":
                depth += 1 if text in "{[(" else -1
                assert depth >= 0, source
            last_code_line = source.count("\n", 0, match.end())
        cursor = match.end()
    return fields
