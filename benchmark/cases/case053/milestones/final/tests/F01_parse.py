# feature: F01
import json

from _helpers import run_command


DRIVER = r'''package main
import (
    "encoding/json"
    "os"
    "github.com/velqora/velqora"
)
func main() {
    var sources []string
    if err := json.NewDecoder(os.Stdin).Decode(&sources); err != nil { panic(err) }
    results := make([]any, 0, len(sources))
    for _, source := range sources {
        p := velqora.Parse(source)
        errors := make([]any, 0)
        for _, e := range p.GetParsingErrors() {
            errors = append(errors, map[string]any{"start_line": e.Start.Line, "start_character": e.Start.Character, "end_line": e.End.Line, "end_character": e.End.Character})
        }
        results = append(results, map[string]any{"source": p.GetSource(), "errors": errors, "variables": p.GetNeededVariables()})
    }
    if err := json.NewEncoder(os.Stdout).Encode(results); err != nil { panic(err) }
}
'''


def inspect_sources(tmp_path, sources):
    driver = tmp_path / "inspect.go"
    driver.write_text(DRIVER, encoding="utf-8")
    result = run_command(["go", "run", str(driver)], input=json.dumps(sources), timeout=120)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_parse_source_and_located_errors(tmp_path):
    valid = "\n// Keep this comment and spacing\nvars {\n  number $count\n}\n"
    malformed = "vars {\n  number $count =\n}\n"
    statement = "send [USD 1] (source = @a destination = @b)\n"
    # Only line 3 is malformed: a missing closing bracket before the parenthesis.
    later = statement * 3 + "send [USD 1 (source = @a destination = @b)\n" + statement
    good, bad, late = inspect_sources(tmp_path, [valid, malformed, later])
    assert good["source"] == valid
    assert good["errors"] == []
    assert bad["source"] == malformed
    assert bad["errors"]
    assert any(error["start_line"] in (1, 2) and error["start_character"] >= 0
               and error["end_line"] >= error["start_line"] for error in bad["errors"])
    assert late["source"] == later
    assert late["errors"]
    assert all(error["start_line"] >= 3 for error in late["errors"]), late["errors"]
    assert any(error["start_line"] == 3 and 0 <= error["start_character"] <= len(later.splitlines()[3]) and
               (error["end_line"], error["end_character"]) >= (error["start_line"], error["start_character"])
               for error in late["errors"]), late["errors"]


def test_external_variable_names_and_types(tmp_path):
    sources = [
        "vars {\n account $payer\n asset $currency\n string $memo\n number $count\n portion $share\n monetary $amount\n number $derived = 42\n account $owner = @alice\n}\n",
        "vars {\n number $derived = 42\n}\n",
        "vars {}\n",
        "",
    ]
    results = inspect_sources(tmp_path, sources)
    assert all(result["errors"] == [] for result in results)
    assert results[0]["variables"] == {
        "payer": "account", "currency": "asset", "memo": "string",
        "count": "number", "share": "portion", "amount": "monetary",
    }
    assert all(result["variables"] == {} for result in results[1:])
    renamed = "vars { string $later number $count = 8 account $other }"
    one, empty, two = inspect_sources(tmp_path, [renamed, "", 'vars { monetary $updated portion $piece string $memo = "fixed" }'])
    assert one["variables"] == {"later": "string", "other": "account"}
    assert two["variables"] == {"updated": "monetary", "piece": "portion"}
    assert empty["variables"] == {}
